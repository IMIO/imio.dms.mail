# -*- coding: utf-8 -*-
"""Test views."""

from AccessControl import Unauthorized
from collective.dms.mailcontent.dmsmail import internalReferenceOutgoingMailDefaultValue
from collective.iconifiedcategory.utils import calculate_category_id
from collective.MockMailHost.MockMailHost import MockMailHost
from datetime import datetime
from HTMLParser import HTMLParser
from imio.dms.mail import _
from imio.dms.mail import PERIODS
from imio.dms.mail import PRODUCT_DIR
from imio.dms.mail.adapters import OMApprovalAdapter
from imio.dms.mail.browser.views import ImioRecreateSessionView
from imio.dms.mail.browser.views import parse_query
from imio.dms.mail.browser.views import SessionAnnotationInfoView
from imio.dms.mail.interfaces import IOMApproval
from imio.dms.mail.interfaces import ISignRequestApproval
from imio.dms.mail.testing import change_user
from imio.dms.mail.testing import create_sign_request
from imio.dms.mail.testing import DMSMAIL_INTEGRATION_TESTING
from imio.dms.mail.utils import COLLABORA_LOCK
from imio.dms.mail.utils import COLLABORA_LOCK_ID
from imio.dms.mail.utils import DummyView
from imio.dms.mail.utils import get_collabora_lock_id
from imio.dms.mail.utils import sub_create
from imio.esign.config import set_esign_registry_enforce_signers_order
from imio.esign.config import set_esign_registry_file_url
from imio.esign.config import set_esign_registry_signers_order
from imio.esign.utils import add_files_to_session
from imio.esign.utils import get_session_annotation
from imio.helpers.content import get_object
from imio.helpers.content import richtextval
from imio.helpers.emailer import get_mail_host
from imio.helpers.test_helpers import ImioTestHelpers
from persistent.list import PersistentList
from plone import api
from plone.app.testing import login
from plone.app.testing import logout
from plone.dexterity.utils import createContentInContainer
from plone.locking.interfaces import ILockable
from plone.namedfile.file import NamedBlobFile
from Products.CMFPlone.utils import safe_unicode
from z3c.relationfield import RelationValue
from zExceptions import Forbidden
from zope.annotation.interfaces import IAnnotations
from zope.component import getUtility
from zope.i18n import translate
from zope.intid import IIntIds

import json
import mock
import re
import unittest


COLLABORA_EDIT = "imio.dms.mail.browser.settings.IImioDmsMailConfig.collabora_edit"
COLLABORA_DISCOVERY = (
    '<wopi-discovery><net-zone name="external-http"><app name="application/vnd.oasis.opendocument.text">'
    '<action name="edit" ext="" urlsrc="http://collabora:9980/browser/dist/cool.html?"/></app></net-zone>'
    "</wopi-discovery>"
)


class TestReplyForm(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]

    def test_updateFields(self):
        imail1 = get_object(oid="courrier1", ptype="dmsincomingmail")
        view = imail1.unrestrictedTraverse("@@reply")
        view.updateFields()
        form = self.portal.REQUEST.form
        expected_linked_mails = ("/".join(imail1.getPhysicalPath()),)
        self.assertEqual(form["form.widgets.reply_to"], expected_linked_mails)
        self.assertEqual(translate(view.label), u"Reply to E0001 - Courrier 1")
        expected_recipients = ("/plone/contacts/electrabel",)
        self.assertEqual(form["form.widgets.recipients"], expected_recipients)

    def test_add(self):
        change_user(self.portal)
        imail1 = get_object(oid="courrier1", ptype="dmsincomingmail")
        omail1 = api.content.create(
            container=self.portal["outgoing-mail"], type="dmsoutgoingmail", id="newo1", title="TEST"
        )
        view = imail1.unrestrictedTraverse("@@reply")
        view.add(omail1)
        self.assertIn("newo1", self.portal["outgoing-mail"][datetime.now().strftime(PERIODS["week"])])


class TestPloneView(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]

    def test_showEditableBorder(self):
        view = get_object(oid="courrier1", ptype="dmsincomingmail").unrestrictedTraverse("@@plone")
        self.assertEqual(view.showEditableBorder(), False)
        view = self.portal["front-page"].unrestrictedTraverse("@@plone")
        self.assertEqual(view.showEditableBorder(), True)


class TestContactSuggest(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        self.ctct = self.portal["contacts"]
        self.elec = self.ctct["electrabel"]
        self.pf = self.ctct["personnel-folder"]
        self.pgo = self.portal["contacts"]["plonegroup-organization"]

    def test_parse_query(self):
        self.assertEqual(parse_query("dir*"), {"SearchableText": "dir*"})
        self.assertEqual(parse_query("director(organization)"), {"SearchableText": "director* AND organization*"})

    def test_type_term_search(self):
        pc = self.portal.portal_catalog
        self.assertIn("held_position", {b.portal_type for b in pc(**parse_query("electrabel"))})
        self.assertSetEqual({b.portal_type for b in pc(**parse_query("organisation electrabel"))}, {"organization"})
        self.assertSetEqual({b.portal_type for b in pc(**parse_query("poste electrabel"))}, {"held_position"})
        with api.env.adopt_roles(["Manager"]):
            api.content.create(container=self.ctct["contact-lists-folder"], type="contact_list", id="cl", title=u"Amis")
        self.assertListEqual([b.id for b in pc(**parse_query("liste amis"))], ["cl"])

    def test_call_ContactSuggest(self):
        imail1 = get_object(oid="courrier1", ptype="dmsincomingmail")
        view = imail1.unrestrictedTraverse("@@contact-autocomplete-suggest")
        # no term
        self.assertEqual(view(), "[]")
        # term electra
        view.request["term"] = "electra"
        ret = json.loads(view())
        self.assertEqual(ret.pop(0), {"text": "Electrabel", "id": self.elec.UID()})
        self.assertEqual(ret.pop(0), {"text": "Electrabel / Travaux 1", "id": self.elec["travaux"].UID()})
        self.assertEqual(
            ret.pop(0),
            {
                "text": "Monsieur Jean Courant, Agent (Electrabel)",
                "id": self.ctct["jeancourant"]["agent-electrabel"].UID(),
            },
        )
        self.assertEqual(ret.pop(0), {"text": "Monsieur Jean Courant", "id": self.ctct["jeancourant"].UID()})
        self.assertEqual(ret.pop(0), {"text": "Electrabel [TOUT]", "id": "l:%s" % self.elec.UID()})
        self.assertEqual(
            ret.pop(0), {"text": "Electrabel / Travaux 1 [TOUT]", "id": "l:%s" % self.elec["travaux"].UID()}
        )

    def test_call_SenderSuggest(self):
        omail1 = get_object(oid="courrier1", ptype="dmsincomingmail")
        view = omail1.unrestrictedTraverse("@@sender-autocomplete-suggest")
        # no term
        self.assertEqual(view(), "[]")
        # search held position
        view.request["term"] = "agent evenements"
        ret = json.loads(view())
        self.assertEqual(
            ret.pop(0),
            {
                "text": u"Monsieur Fred Agent, Agent Événements (Mon organisation / Événements)",
                "id": self.pf["agent"]["agent-evenements"].UID(),
            },
        )
        self.assertEqual(
            ret.pop(0),
            {
                "text": u"Monsieur Stef Agent, Agent Événements (Mon organisation / Événements)",
                "id": self.pf["agent1"]["agent-evenements"].UID(),
            },
        )
        # search organization
        view.request["term"] = "direction générale grh"
        ret = json.loads(view())
        self.assertEqual(
            ret.pop(0),
            {
                "text": u"Mon organisation / Direction générale / GRH",
                u"id": self.pgo["direction-generale"]["grh"].UID(),
            },
        )
        self.assertEqual(
            ret.pop(0),
            {
                "text": u"Monsieur Fred Agent, Agent GRH (Mon organisation / Direction générale / GRH)",
                "id": self.pf["agent"]["agent-grh"].UID(),
            },
        )
        self.assertEqual(
            ret.pop(0),
            {
                "text": u"Monsieur Michel Chef, Responsable GRH (Mon organisation / Direction générale / GRH)",
                "id": self.pf["chef"]["responsable-grh"].UID(),
            },
        )
        self.assertEqual(
            ret.pop(0),
            {
                "text": u"Mon organisation / Direction générale / GRH [TOUT]",
                u"id": "l:%s" % self.pgo["direction-generale"]["grh"].UID(),
            },
        )


class TestServerSentEvents(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        change_user(self.portal)

    def test_call(self):
        omail1 = get_object(oid="reponse1", ptype="dmsoutgoingmail")
        omf = omail1["1"]
        sse_vw = omail1.restrictedTraverse("server_sent_events")
        eee_vw = omf.restrictedTraverse("@@externalEditorEnabled")

        # a dmsommainfile has been added manually and we go back on the dmsoutgoingmail
        self.assertEqual(omf.conversion_finished, True)
        self.assertFalse(hasattr(omf, "generated"))
        self.assertEqual(sse_vw(), u"")  # no refresh

        # a dmsommainfile has been generated
        omf.generated = 1
        omf.conversion_finished = True
        self.assertEqual(sse_vw(), u"")  # no refresh
        self.assertEqual(omf.generated, 2)  # waiting external edition
        # we lock like zopeedit
        omf.restrictedTraverse("docs_lock-unlock")()
        self.assertTrue(eee_vw.isObjectLocked())
        self.assertEqual(sse_vw(), u"")  # no refresh
        self.assertEqual(omf.generated, 3)  # was always waiting but will end
        self.assertEqual(sse_vw(), u"")  # no refresh
        self.assertEqual(omf.generated, 3)  # no more waiting but locked
        # we unlock
        omf.restrictedTraverse("docs_lock-unlock")(unlock=1)
        self.assertFalse(eee_vw.isObjectLocked())
        res = sse_vw()
        # u'data: {"path": "/plone/outgoing-mail/reponse1/1", "id": "1", "refresh": true}\n\n'
        self.assertIn('"id": "1", "refresh": true', res)  # we refresh

        # a dmsommainfile is edited with zopeedit
        self.assertFalse(hasattr(omf, "generated"))
        self.assertFalse(hasattr(omf, "conversion_finished"))
        self.assertEqual(sse_vw(), u"")  # no refresh
        # we lock like zopeedit
        omf.restrictedTraverse("docs_lock-unlock")()
        self.assertTrue(eee_vw.isObjectLocked())
        self.assertEqual(sse_vw(), u"")  # no refresh
        # we save the file in the editor but dont close it
        omf.conversion_finished = True
        self.assertEqual(sse_vw(), u"")  # no refresh
        self.assertEqual(omf.generated, 3)  # set as no more waiting
        # we unlock
        omf.restrictedTraverse("docs_lock-unlock")(unlock=1)
        self.assertFalse(eee_vw.isObjectLocked())
        res = sse_vw()
        # u'data: {"path": "/plone/outgoing-mail/reponse1/1", "id": "1", "refresh": true}\n\n'
        self.assertIn('"id": "1", "refresh": true', res)  # we refresh

        # a dmsommainfile is saved in Collabora: only the page of the user who saved it refreshes
        omf.generated = 3
        omf.edited_by = "siteadmin"
        omf.conversion_finished = True
        change_user(self.portal, "chef")
        self.assertEqual(sse_vw(), u"")  # no refresh
        self.assertTrue(omf.conversion_finished)
        change_user(self.portal)
        self.assertIn('"id": "1", "refresh": true', sse_vw())  # we refresh
        self.assertFalse(hasattr(omf, "edited_by"))


class TestUpdateItem(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]

    def test_call(self):
        imail1 = get_object(oid="courrier1", ptype="dmsincomingmail")
        self.assertIsNone(imail1.assigned_user)
        view = imail1.unrestrictedTraverse("@@update_item")
        # called without form value
        view()
        self.assertIsNone(imail1.assigned_user)
        # called with form value
        form = self.portal.REQUEST.form
        form["assigned_user"] = "chef"
        view()
        self.assertEqual(imail1.assigned_user, "chef")


class TestSendEmail(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        change_user(self.portal)

    def test_call(self):
        omail1 = get_object(oid="reponse1", ptype="dmsoutgoingmail")
        omail1.send_modes = [u"email"]
        omail1.email_subject = u"Email subject"
        omail1.email_sender = u"sender@mio.be"
        omail1.email_recipient = u"contakt@mio.be"
        omail1.email_body = richtextval(u"My email content.")
        view = omail1.unrestrictedTraverse("@@send_email")
        # Status before call
        self.assertEqual(api.content.get_state(omail1), "created")
        self.assertIsNone(omail1.email_status)
        MockMailHost.secureSend = MockMailHost.send
        mail_host = get_mail_host()
        mail_host.reset()
        # view call
        view()
        # self.assertIn("Subject: =?utf-8?q?Email_subject?=\n", mail_host.messages[0])
        self.assertIn("Subject: Email subject\n", mail_host.messages[0])
        self.assertIn("My email content.", mail_host.messages[0])
        self.assertEqual(api.content.get_state(omail1), "sent")
        self.assertIsNotNone(omail1.email_status)
        # also sent by post: not closed while not printed
        omail2 = get_object(oid="reponse2", ptype="dmsoutgoingmail")
        omail2.send_modes = [u"email", u"post"]
        omail2.email_subject = u"Email subject"
        omail2.email_sender = u"sender@mio.be"
        omail2.email_recipient = u"contakt@mio.be"
        omail2.email_body = richtextval(u"My email content.")
        state = api.content.get_state(omail2)
        view = omail2.unrestrictedTraverse("@@send_email")
        view()
        self.assertIsNotNone(omail2.email_status)
        self.assertEqual(api.content.get_state(omail2), state)
        omail2.add_print_status()
        view()
        self.assertEqual(api.content.get_state(omail2), "sent")


class TestRenderEmailSignature(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        self.pgo = self.portal.contacts["plonegroup-organization"]
        self.pgo.use_parent_address = False
        self.pgo.street = u"Rue Léon Morel"
        self.pgo.number = u"1"
        self.pgo.zip_code = u"5032"
        self.pgo.city = u"Isnes"
        self.pgo.email = u"contakt@mio.be"

    def test_call(self):
        model = api.portal.get_registry_record(
            "imio.dms.mail.browser.settings.IImioDmsMailConfig.omail_email_signature"
        )
        self.assertIn("http://localhost:8081/", model)  # $url well replaced by PUBLIC_URL
        omail1 = get_object(oid="reponse1", ptype="dmsoutgoingmail")
        view = omail1.unrestrictedTraverse("@@render_email_signature")
        self.assertIn("sender", view.namespace)
        self.assertEqual(view.namespace["sender"]["org_full_title"], u"Direction générale - GRH")
        self.assertEqual(view.namespace["sender"]["person"].title, u"Monsieur Michel Chef")
        # ctct_det = view.namespace['dghv'].get_ctct_det(view.namespace['sender']['hp'])
        rendered = view().output
        self.assertIn(u">Michel Chef<", rendered)
        self.assertIn(u">Responsable GRH<", rendered)
        self.assertIn(u">Direction générale<", rendered)
        self.assertIn(u">GRH<", rendered)
        self.assertIn(u">chef@macommune.be<", rendered)
        self.assertIn(u">012/34.56.79<", rendered)
        self.assertIn(u">Rue Léon Morel, 1<", rendered)
        self.assertIn(u">5032 Isnes<", rendered)


class TestSessionAnnotationInfoView(unittest.TestCase, ImioTestHelpers):
    """Test SessionAnnotationInfoView"""

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        change_user(self.portal)
        self.om1 = get_object(oid="reponse1", ptype="dmsoutgoingmail")
        self.view = SessionAnnotationInfoView(self.om1, self.portal.REQUEST)
        self.pf = self.portal["contacts"]["personnel-folder"]
        self.pgof = self.portal["contacts"]["plonegroup-organization"]

    def _setup_esign_omail(self):
        """Create a new outgoing mail with esign enabled and two files."""
        login(self.layer["app"], "admin")
        self.portal.portal_setup.runImportStepFromProfile(
            "profile-imio.dms.mail:singles", "imiodmsmail-activate-om-signing", run_dependencies=False
        )
        # the examples step enforces a signers order: start without it
        set_esign_registry_enforce_signers_order(False)
        set_esign_registry_signers_order([])
        set_esign_registry_file_url("https://downloads.files.com")
        intids = getUtility(IIntIds)
        params = {
            "title": u"Courrier test esign",
            "internal_reference_no": internalReferenceOutgoingMailDefaultValue(
                DummyView(self.portal, self.portal.REQUEST)
            ),
            "mail_type": "courrier",
            "treating_groups": self.pgof["direction-generale"]["grh"].UID(),
            "recipients": [RelationValue(intids.getId(self.portal["contacts"]["jeancourant"]))],
            "assigned_user": "agent",
            "sender": self.portal["contacts"]["jeancourant"]["agent-electrabel"].UID(),
            "send_modes": u"post",
            "signers": [
                {
                    "number": 1,
                    "signer": self.pf["dirg"]["directeur-general"].UID(),
                    "approvings": [u"_themself_"],
                    "editor": True,
                },
                {
                    "number": 2,
                    "signer": self.pf["bourgmestre"]["bourgmestre"].UID(),
                    "approvings": [u"_themself_"],
                    "editor": False,
                },
            ],
            "esign": True,
        }
        omail = sub_create(self.portal["outgoing-mail"], "dmsoutgoingmail", datetime.now(), "om-esign", **params)
        filename = u"Réponse salle.odt"
        ct = self.portal["annexes_types"]["outgoing_dms_files"]["outgoing-dms-file"]
        files = []
        with open("%s/batchimport/toprocess/outgoing-mail/%s" % (PRODUCT_DIR, filename), "rb") as fo:
            file_object = NamedBlobFile(fo.read(), filename=filename)
            files.append(
                createContentInContainer(
                    omail,
                    "dmsommainfile",
                    id="file0",
                    scan_id="012999900000601",
                    file=file_object,
                    content_category=calculate_category_id(ct),
                )
            )
        view = omail.restrictedTraverse("persistent-document-generation")
        view.pod_template = self.portal["templates"]["om"]["main"]
        view.output_format = "odt"
        files.append(view.generate_persistent_doc(view.pod_template, view.output_format))
        return omail, files, IOMApproval(omail)

    def _approve_all_files(self, omail, files, approval):
        """Approve all files through the full two-signer approval process."""
        pw = self.portal.portal_workflow
        pw.doActionFor(omail, "propose_to_approve")
        approval.approve_file(files[0], "dirg", transition="propose_to_be_signed")
        approval.approve_file(files[1], "dirg", transition="propose_to_be_signed")
        approval.approve_file(files[1], "bourgmestre", transition="propose_to_be_signed")
        approval.approve_file(files[0], "bourgmestre", transition="propose_to_be_signed")

    def test_annot_html(self):
        """Test approval_annot_html and esign_session_html."""
        def fmt_dt(dte):
            """Format a datetime like the view does."""
            return u"datetime({})".format(dte.strftime("%d/%m/%Y %H:%M:%S"))

        omail, files, approval = self._setup_esign_omail()
        self._approve_all_files(omail, files, approval)

        view = SessionAnnotationInfoView(omail, self.portal.REQUEST)

        # approval annot html
        self.assertEqual(
            HTMLParser().unescape(view.approval_annot_html),
            u"""{{
  "approval": [
    [
      {{
        "approved_by": "dirg",
        "approved_on": {},
        "status": "a",
      }},
      {{
        "approved_by": "dirg",
        "approved_on": {},
        "status": "a",
      }},
    ],
    [
      {{
        "approved_by": "bourgmestre",
        "approved_on": {},
        "status": "a",
      }},
      {{
        "approved_by": "bourgmestre",
        "approved_on": {},
        "status": "a",
      }},
    ],
  ],
  "approvers": [
    [
      "dirg",
    ],
    [
      "bourgmestre",
    ],
  ],
  "current_nb": -1,
  "editors": [
    True,
    False,
  ],
  "files": [
    "{uid1}",
    "{uid2}",
  ],
  "pdf_files": [
    [
      "{puid1}",
    ],
    [
      "{puid2}",
    ],
  ],
  "session_ids": [
    0,
  ],
  "signers": [
    [
      "dirg",
      "Maxime DG",
      "Directeur Général",
    ],
    [
      "bourgmestre",
      "Paul BM",
      "Bourgmestre",
    ],
  ],
}}""".format(  # noqa E501
                fmt_dt(approval.annot["approval"][0][0]["approved_on"]),
                fmt_dt(approval.annot["approval"][0][1]["approved_on"]),
                fmt_dt(approval.annot["approval"][1][0]["approved_on"]),
                fmt_dt(approval.annot["approval"][1][1]["approved_on"]),
                folder_name=omail.__parent__.__name__,
                uid1=approval.files_uids[0],
                uid2=approval.files_uids[1],
                puid1=approval.pdf_files_uids[0][0],
                puid2=approval.pdf_files_uids[1][0],
            ),
        )

        # esign essions property
        esign_sessions = view.esign_sessions
        self.assertEqual(len(esign_sessions), 1)
        esign_session = esign_sessions[0]
        self.assertIsInstance(esign_session, tuple)
        self.assertEqual(esign_session[0], 0)

        # esign session html
        # self.maxDiff = None
        self.assertEqual(
            HTMLParser().unescape(view.esign_session_html(esign_session[1])),
            u"""{{
  "acroform": True,
  "client_id": "0129999",
  "discriminators": [
    "dmsoutgoingmail",
  ],
  "files": [
    {{
      "context_uid": <a href='http://nohost/plone/outgoing-mail/{folder_name}/om-esign/view' title='/plone/outgoing-mail/{folder_name}/om-esign'>Courrier test esign</a> ({c_uid}),
      "filename": "Modele de base S0010 Courrier test esign__{pdf2_uid}.pdf",
      "scan_id": "012999900000602",
      "status": "",
      "title": "Modele de base S0010 Courrier test esign.pdf",
      "uid": <a href='http://nohost/plone/outgoing-mail/{folder_name}/om-esign/modele-de-base-s0010-courrier-test-esign.pdf/view' title='/plone/outgoing-mail/{folder_name}/om-esign/modele-de-base-s0010-courrier-test-esign.pdf'>Modele de base S0010 Courrier test esign.pdf</a> ({pdf2_uid}),
    }},
    {{
      "context_uid": <a href='http://nohost/plone/outgoing-mail/{folder_name}/om-esign/view' title='/plone/outgoing-mail/{folder_name}/om-esign'>Courrier test esign</a> ({c_uid}),
      "filename": "Réponse salle__{pdf1_uid}.pdf",
      "scan_id": "012999900000601",
      "status": "",
      "title": "Réponse salle.odt",
      "uid": <a href='http://nohost/plone/outgoing-mail/{folder_name}/om-esign/file0/view' title='/plone/outgoing-mail/{folder_name}/om-esign/file0'>Réponse salle.odt</a> ({pdf1_uid}),
    }},
  ],
  "last_update": {last_update},
  "returns": [],
  "seal": False,
  "sign_id": "012999900000",
  "sign_url": None,
  "signers": [
    {{
      "email": "dirg@macommune.be",
      "fullname": "Maxime DG",
      "position": "Directeur Général",
      "status": "",
      "userid": "dirg",
    }},
    {{
      "email": "bourgmestre@macommune.be",
      "fullname": "Paul BM",
      "position": "Bourgmestre",
      "status": "",
      "userid": "bourgmestre",
    }},
  ],
  "size": {size},
  "state": "draft",
  "title": "[iA.Docs] Courrier sortant - 012999900000",
  "watchers": [],
}}""".format(  # noqa E501
                c_uid=omail.UID(),
                pdf1_uid=api.content.get(omail.absolute_url_path() + "/file0").UID(),
                pdf2_uid=api.content.get(omail.absolute_url_path()
                                         + "/modele-de-base-s0010-courrier-test-esign.pdf").UID(),
                folder_name=omail.__parent__.__name__,
                last_update=fmt_dt(get_session_annotation()["sessions"][0]["last_update"]),
                size=api.content.get(omail.absolute_url_path() + "/file0").file.size
                + api.content.get(omail.absolute_url_path()
                                  + "/modele-de-base-s0010-courrier-test-esign.pdf").file.size,
            ),
        )

    def _setup_esign_sign_request(self):
        """Create an esign sign_request with one file (the view is also registered for sign_request)."""
        login(self.layer["app"], "admin")
        self.portal.portal_setup.runImportStepFromProfile(
            "profile-imio.dms.mail:singles", "imiodmsmail-activate-sign-request", run_dependencies=False
        )
        set_esign_registry_file_url("https://downloads.files.com")
        return create_sign_request(self.portal, oid="sr-esign", nb_files=1, esign=True)

    def test_sign_request_annot_html(self):
        request, files = self._setup_esign_sign_request()
        pw = self.portal.portal_workflow
        pw.doActionFor(request, "propose_to_approve")
        approval = ISignRequestApproval(request)
        for userid in ("dirg", "bourgmestre"):
            approval.approve_file(files[0], userid, transition="propose_to_be_signed")

        view = SessionAnnotationInfoView(request, self.portal.REQUEST)
        # approval annotation rendered as HTML
        html = view.approval_annot_html
        self.assertIn("approved_by", html)
        self.assertIn("dirg", html)
        # esign session created for the request
        self.assertEqual(len(view.esign_sessions), 1)

    def test_sections(self):
        """The approval annotation, then the esign sections (sessions, file annotations)."""
        request, files = self._setup_esign_sign_request()
        pw = self.portal.portal_workflow
        pw.doActionFor(request, "propose_to_approve")
        approval = ISignRequestApproval(request)
        for userid in ("dirg", "bourgmestre"):
            approval.approve_file(files[0], userid, transition="propose_to_be_signed")
        view = SessionAnnotationInfoView(request, self.portal.REQUEST)
        sections = view.sections()
        self.assertEqual([title for title, html in sections][:2], [u"Approval annotation", u"Session 0"])
        self.assertEqual(sections[0][1], view.approval_annot_html)
        self.assertIn(u"<h2>Approval annotation</h2>", view())


class TestObjectRenameTitleView(unittest.TestCase):
    """Test ObjectRenameTitleView (replaces the legacy CMF skin form)."""

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        change_user(self.portal)

    def test_call(self):
        omail = get_object(oid="reponse1", ptype="dmsoutgoingmail")
        omf = omail["1"]
        original_title = omf.Title()
        request = self.portal.REQUEST
        token = omf.restrictedTraverse("@@authenticator").token()

        # GET: form renders with current title pre-filled
        request.form.clear()
        request["HTTP_REFERER"] = omail.absolute_url() + "?foo=bar"
        view = omf.restrictedTraverse("@@object_rename_title")
        rendered = view()
        self.assertIn(u'name="new_title"', rendered)
        self.assertIn(original_title, rendered)
        self.assertEqual(view.orig_template, omail.absolute_url())
        self.assertEqual(omf.Title(), original_title)

        # POST with empty title: re-renders with error, title unchanged
        request.form.clear()
        request.form.update({
            "form.submitted": "1",
            "_authenticator": token,
            "new_title": u"   ",
            "orig_template": omail.absolute_url(),
            "form.button.RenameAll": "Rename All",
        })
        view = omf.restrictedTraverse("@@object_rename_title")
        rendered = view()
        self.assertTrue(view.error)
        self.assertIn(u"field error", rendered)
        self.assertEqual(omf.Title(), original_title)

        # POST with new title: persists, reindexes, redirects
        new_title = u"Nouveau titre éàü"
        request.form.clear()
        request.form.update({
            "form.submitted": "1",
            "_authenticator": token,
            "new_title": new_title,
            "orig_template": omail.absolute_url(),
            "form.button.RenameAll": "Rename All",
        })
        view = omf.restrictedTraverse("@@object_rename_title")
        view()
        self.assertEqual(omf.Title(), new_title)
        self.assertEqual(request.response.getHeader("Location"), omail.absolute_url())
        brain = api.content.find(UID=omf.UID())[0]
        self.assertEqual(safe_unicode(brain.Title), new_title)


class TestImioRecreateSessionView(unittest.TestCase):
    """Tests for the dms.mail override ImioRecreateSessionView."""

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        self.pf = self.portal["contacts"]["personnel-folder"]
        self.pgof = self.portal["contacts"]["plonegroup-organization"]
        login(self.layer["app"], "admin")
        self.portal.portal_setup.runImportStepFromProfile(
            "profile-imio.dms.mail:singles", "imiodmsmail-activate-om-signing", run_dependencies=False
        )
        set_esign_registry_file_url("https://downloads.files.com")
        self.portal.REQUEST.form.clear()

    def _make_omail_with_session(self):
        """Create an outgoing mail, directly build an esign session for one of its files, and
        put the session in the refused state.  Also registers the session_id in the approval
        annotation, mirroring what add_mail_files_to_session does during a real workflow."""
        intids = getUtility(IIntIds)
        params = {
            "title": u"Courrier recreate test",
            "internal_reference_no": internalReferenceOutgoingMailDefaultValue(
                DummyView(self.portal, self.portal.REQUEST)
            ),
            "mail_type": "courrier",
            "treating_groups": self.pgof["direction-generale"]["grh"].UID(),
            "recipients": [RelationValue(intids.getId(self.portal["contacts"]["jeancourant"]))],
            "assigned_user": "agent",
            "sender": self.portal["contacts"]["jeancourant"]["agent-electrabel"].UID(),
            "send_modes": u"post",
            "signers": [
                {
                    "number": 1,
                    "signer": self.pf["dirg"]["directeur-general"].UID(),
                    "approvings": [u"_themself_"],
                    "editor": True,
                },
            ],
            "esign": True,
        }
        omail = sub_create(
            self.portal["outgoing-mail"], "dmsoutgoingmail", datetime.now(), "om-recreate", **params
        )
        ct = self.portal["annexes_types"]["outgoing_dms_files"]["outgoing-dms-file"]
        filename = u"Réponse salle.odt"
        with open("%s/batchimport/toprocess/outgoing-mail/%s" % (PRODUCT_DIR, filename), "rb") as fo:
            file_obj = createContentInContainer(
                omail,
                "dmsommainfile",
                id="file0",
                scan_id="012999900000603",
                file=NamedBlobFile(fo.read(), filename=filename),
                content_category=calculate_category_id(ct),
            )

        signers = [("dirg", "dirg@macommune.be", u"Maxime DG", u"Directeur Général")]
        old_id, _session = add_files_to_session(
            signers, [file_obj.UID()], title=_("[iA.Docs] Session {sign_id}")
        )[-1]
        # Flip to refused
        annot = get_session_annotation()
        annot["sessions"][old_id]["state"] = "refused"
        # Mirror what the approval adapter does: register session_id
        approval = OMApprovalAdapter(omail)
        if "session_ids" not in approval.annot:
            approval.annot["session_ids"] = PersistentList()
        approval.annot["session_ids"].append(old_id)
        return omail, old_id

    def test_call(self):
        """Recreation appends new session id to approval.session_ids and reindexes the mail;
        a failed recreation (bad session id) leaves session_ids unchanged."""
        omail, old_id = self._make_omail_with_session()
        approval = OMApprovalAdapter(omail)
        pc = api.portal.get_tool("portal_catalog")

        # --- Failed recreation: bad session id — session_ids unchanged ---
        before = list(approval.session_ids)
        self.portal.REQUEST.form["esign_session_id"] = "9999"
        view = ImioRecreateSessionView(self.portal, self.portal.REQUEST)
        view()
        self.assertIsNone(view._new_session_id)
        self.assertEqual(list(approval.session_ids), before)

        # --- Successful recreation: new id appended, mail reindexed, signers sorted on the current order ---
        bourg_hp = self.pf["bourgmestre"]["bourgmestre"].UID()
        omail.signers = list(omail.signers) + [
            {"number": 2, "signer": bourg_hp, "approvings": [u"_themself_"], "editor": False},
        ]
        get_session_annotation()["sessions"][old_id]["signers"].append(
            {"userid": "bourgmestre", "email": "bourgmestre@macommune.be", "fullname": u"Paul BM",
             "position": u"Bourgmestre", "status": ""}
        )
        set_esign_registry_signers_order([bourg_hp])
        set_esign_registry_enforce_signers_order(True)
        self.portal.REQUEST.form["esign_session_id"] = str(old_id)
        view = ImioRecreateSessionView(self.portal, self.portal.REQUEST)
        view()
        new_id = view._new_session_id
        self.assertIsNotNone(new_id)
        self.assertNotEqual(new_id, old_id)
        self.assertIn(old_id, approval.session_ids)
        self.assertIn(new_id, approval.session_ids)
        brains = pc(UID=omail.UID())
        self.assertEqual(len(brains), 1)
        self.assertEqual(brains[0].UID, omail.UID())
        annot = get_session_annotation()
        # the old session is consumed by the recreation, the new one gets a title with the new sign_id
        self.assertNotIn(old_id, annot["sessions"])
        self.assertEqual(annot["sessions"][new_id]["title"], u"[iA.Docs] Courrier sortant - 012999900001")
        self.assertEqual([sig["userid"] for sig in annot["sessions"][new_id]["signers"]], ["bourgmestre", "dirg"])


class TestCollaboraOrZopeEditView(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        self.request = self.layer["request"]
        change_user(self.portal)
        # an unconfigured collabora server url avoids any discovery call
        api.portal.set_registry_record("collective.collabora.collabora_server_url", u"")

    def test_call(self):
        omf = get_object(oid="reponse1", ptype="dmsoutgoingmail")["1"]
        template = self.portal["templates"]["om"]["main"]
        style = self.portal["templates"]["om"]["style"]
        for obj in (omf, template, style):
            # collabora edit disabled: zopeedit
            obj.restrictedTraverse("external_edit")()
            self.assertEqual(self.request.response.getHeader("location"),
                             "{}/externalEdit_/{}.zem".format(obj.aq_parent.absolute_url(), obj.getId()))
            # collabora edit enabled: collabora
            api.portal.set_registry_record(COLLABORA_EDIT, True)
            self.assertIn("collabora_server_url n'est pas configur", obj.restrictedTraverse("external_edit")())
            api.portal.set_registry_record(COLLABORA_EDIT, False)
        # collabora page: closing goes to close_url, no download nor metadata edit buttons
        api.portal.set_registry_record(COLLABORA_EDIT, True)
        api.portal.set_registry_record("collective.collabora.collabora_server_url", u"http://collabora:9980")
        with mock.patch("requests.get") as requests_get:
            requests_get.return_value.configure_mock(status_code=200, text=COLLABORA_DISCOVERY)
            for obj in (omf, template):
                html = obj.restrictedTraverse("external_edit")()
                close_link = re.search(r'<a class="btn btn-primary context"[^>]*>', html).group(0)
                self.assertIn('href="{}"'.format(obj.aq_parent.absolute_url()), close_link)
                self.assertIn("cool-iframe", html)
                self.assertNotIn("standalone download", html)
                self.assertNotIn("standalone edit", html)
                # saving goes through collabora_edit.js, which can cancel without autosave
                self.assertIn("dms_collabora_save_and_close", html)
                self.assertIn("standalone cancel", html)
                # leaving releases the Collabora lock
                self.assertIn('data-unlock-url="{}/@@collabora-unlock"'.format(obj.absolute_url()), html)
            api.portal.set_registry_record(
                "imio.dms.mail.browser.settings.IImioDmsMailConfig.collabora_autosave", True
            )
            self.assertNotIn("standalone cancel", omf.restrictedTraverse("external_edit")())
        api.portal.set_registry_record(COLLABORA_EDIT, False)
        # zopeedit needs the modify permission, as before collabora
        change_user(self.portal, "agent")
        self.assertRaises(Unauthorized, template.restrictedTraverse("external_edit"))

    def test_can_edit(self):
        omf = get_object(oid="reponse1", ptype="dmsoutgoingmail")["1"]
        self.assertTrue(omf.restrictedTraverse("external_edit").can_edit)
        # siteadmin edits the file in Collabora: the service head only gets a read-only editor
        ILockable(omf).lock(COLLABORA_LOCK)
        change_user(self.portal, "chef")
        self.assertFalse(omf.restrictedTraverse("external_edit").can_edit)

    def test_close_url(self):
        omail = get_object(oid="reponse1", ptype="dmsoutgoingmail")
        template = self.portal["templates"]["om"]["main"]
        dashboard = self.portal["templates"].absolute_url()
        self.request["HTTP_REFERER"] = dashboard
        # mail file: its mail, whatever the page it was opened from
        self.assertEqual(omail["1"].restrictedTraverse("external_edit").close_url, omail.absolute_url())
        # template: the page it was opened from
        self.assertEqual(template.restrictedTraverse("external_edit").close_url, dashboard)
        # template opened from outside the site or without referer: its folder
        for referer in ("http://elsewhere/page", self.portal.absolute_url() + ".elsewhere/page", ""):
            self.request["HTTP_REFERER"] = referer
            self.assertEqual(
                template.restrictedTraverse("external_edit").close_url, self.portal["templates"]["om"].absolute_url()
            )


class TestCollaboraSettingsView(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        self.request = self.layer["request"]

    def test_call(self):
        # Collabora fetches the settings without credentials
        logout()
        view = self.portal.restrictedTraverse("@@collabora-settings")
        self.assertEqual(
            json.loads(view()),
            {
                "kind": "user",
                "browsersetting": [
                    {
                        "uri": "{}/@@collabora-settings/browsersetting.json".format(self.portal.absolute_url()),
                        "stamp": "1",
                    }
                ],
            },
        )
        self.assertEqual(self.request.response.getHeader("Content-Type"), "application/json")
        settings = json.loads(view.publishTraverse(self.request, "browsersetting.json")())
        self.assertEqual(sorted(settings), ["drawing", "presentation", "spreadsheet", "text"])
        self.assertEqual(settings["text"], {"onboardingTourSeen": True})


class TestCollaboraUnlockView(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        self.request = self.layer["request"]
        change_user(self.portal)

    def unlock(self, obj):
        self.request["_authenticator"] = self.portal.restrictedTraverse("@@authenticator").token()
        obj.restrictedTraverse("@@collabora-unlock")()

    def test_call(self):
        omf = get_object(oid="reponse1", ptype="dmsoutgoingmail")["1"]
        self.assertRaises(Forbidden, omf.restrictedTraverse("@@collabora-unlock"))
        # siteadmin edits the file in Collabora: the service head cannot unlock it
        ILockable(omf).lock(COLLABORA_LOCK)
        IAnnotations(omf)[COLLABORA_LOCK_ID] = "cool-lock1"
        change_user(self.portal, "chef")
        self.unlock(omf)
        self.assertEqual(get_collabora_lock_id(omf), "cool-lock1")
        # unless collaborative editing lets them edit it too
        api.portal.set_registry_record(
            "imio.dms.mail.browser.settings.IImioDmsMailConfig.collabora_collaborative_edit", True
        )
        self.unlock(omf)
        self.assertIsNone(get_collabora_lock_id(omf))
        # siteadmin unlocks their own Collabora lock, not a metadata edition lock
        change_user(self.portal)
        ILockable(omf).lock(COLLABORA_LOCK)
        IAnnotations(omf)[COLLABORA_LOCK_ID] = "cool-lock2"
        self.unlock(omf)
        self.assertFalse(ILockable(omf).locked())
        ILockable(omf).lock()
        self.unlock(omf)
        self.assertTrue(ILockable(omf).locked())


class TestCreateFromTemplateForm(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        change_user(self.portal)

    def test_form_target(self):
        omail1 = get_object(oid="reponse1", ptype="dmsoutgoingmail")
        view = omail1.restrictedTraverse("@@create-from-template")
        self.assertIsNone(view.form_target)
        # collabora edit opens in a new tab
        api.portal.set_registry_record(COLLABORA_EDIT, True)
        self.assertEqual(view.form_target, "_blank")
