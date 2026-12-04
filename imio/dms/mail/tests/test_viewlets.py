# -*- coding: utf-8 -*-
"""Test views."""
from collections import OrderedDict
from collective.iconifiedcategory.utils import calculate_category_id
from collective.messagesviewlet.message import PseudoMessage
from datetime import datetime
from imio.dms.mail import PRODUCT_DIR
from imio.dms.mail.browser.viewlets import ContactContentBackrefsViewlet
from imio.dms.mail.browser.viewlets import ContextInformationViewlet
from imio.dms.mail.browser.viewlets import ImioAcroformErrorsViewlet
from imio.dms.mail.dmsmail import IImioDmsIncomingMail
from imio.dms.mail.testing import create_sign_request
from imio.dms.mail.testing import DMSMAIL_INTEGRATION_TESTING
from imio.dms.mail.tests.utils import create_om_with_tags
from imio.dms.mail.tests.utils import odt_with_tags
from imio.dms.mail.utils import sub_create
from imio.esign.config import set_esign_registry_enforce_signers_order
from imio.esign.config import set_esign_registry_signers_order
from imio.esign.interfaces import IImioEsignLayer
from imio.helpers.content import get_object
from mock import patch
from plone import api
from plone.app.testing import login
from plone.dexterity.utils import createContentInContainer
from plone.namedfile.file import NamedBlobFile
from Products.Five import BrowserView
from zope.component import queryMultiAdapter
from zope.event import notify
from zope.interface import alsoProvides
from zope.lifecycleevent import ObjectModifiedEvent
from zope.viewlet.interfaces import IViewlet
from zope.viewlet.interfaces import IViewletManager

import unittest


class TestContactContentBackrefsViewlet(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        self.ctct = self.portal["contacts"]
        self.elec = self.ctct["electrabel"]
        self.jean = self.ctct["jeancourant"]
        self.imf = self.portal["incoming-mail"]
        self.omf = self.portal["outgoing-mail"]

    def test_backrefs(self):
        viewlet = ContactContentBackrefsViewlet(self.elec, self.elec.REQUEST, None)
        # configure to see all refs
        api.portal.set_registry_record("imio.dms.mail.browser.settings.IImioDmsMailConfig.all_backrefs_view", True)
        self.assertListEqual(
            [self.portal.unrestrictedTraverse(b.getPath()) for b in viewlet.backrefs()],
            [
                get_object(oid="reponse7", ptype="dmsoutgoingmail"),
                get_object(oid="reponse1", ptype="dmsoutgoingmail"),
                get_object(oid="courrier7", ptype="dmsincomingmail"),
                get_object(oid="courrier1", ptype="dmsincomingmail"),
            ],
        )
        # configure to see only permitted refs
        api.portal.set_registry_record("imio.dms.mail.browser.settings.IImioDmsMailConfig.all_backrefs_view", False)
        self.assertListEqual(viewlet.backrefs(), [])
        # login to get view permission
        login(self.portal, "encodeur")
        self.assertListEqual(
            [b.getObject() for b in viewlet.backrefs()],
            [
                get_object(oid="courrier7", ptype="dmsincomingmail"),
                get_object(oid="courrier1", ptype="dmsincomingmail"),
            ],
        )

    def test_find_relations(self):
        login(self.portal, "encodeur")
        viewlet = ContactContentBackrefsViewlet(self.elec, self.elec.REQUEST, None)
        ret = viewlet.find_relations(from_attribute="sender")
        self.assertSetEqual(
            set([b.getObject() for b in ret]),
            {
                get_object(oid="courrier7", ptype="dmsincomingmail"),
                get_object(oid="courrier1", ptype="dmsincomingmail"),
            },
        )
        ret = viewlet.find_relations(from_interfaces_flattened=IImioDmsIncomingMail)
        self.assertSetEqual(
            set([b.getObject() for b in ret]),
            {
                get_object(oid="courrier7", ptype="dmsincomingmail"),
                get_object(oid="courrier1", ptype="dmsincomingmail"),
            },
        )
        # call on person
        viewlet = ContactContentBackrefsViewlet(self.jean, self.jean.REQUEST, None)
        ret = viewlet.find_relations()
        self.assertSetEqual(
            set([b.getObject() for b in ret]),
            {
                get_object(oid="courrier3", ptype="dmsincomingmail"),
                get_object(oid="courrier9", ptype="dmsincomingmail"),
            },
        )
        # call on held position
        agent = self.jean["agent-electrabel"]
        viewlet = ContactContentBackrefsViewlet(agent, agent.REQUEST, None)
        ret = viewlet.find_relations()
        self.assertSetEqual(set([b.getObject() for b in ret]), {get_object(oid="courrier5", ptype="dmsincomingmail")})

    def test_ContextInformationViewlet(self):
        login(self.portal, "encodeur")
        org_v = ContextInformationViewlet(self.elec, self.elec.REQUEST, None)
        self.assertListEqual(org_v.getAllMessages(), [])
        sorg_v = ContextInformationViewlet(self.elec["travaux"], self.elec.REQUEST, None)
        self.assertTrue(self.elec["travaux"].use_parent_address)
        self.assertListEqual(sorg_v.getAllMessages(), [])
        pers_v = ContextInformationViewlet(self.jean, self.elec.REQUEST, None)
        self.assertEqual(len(pers_v.getAllMessages()), 1)  # no address
        hp_v = ContextInformationViewlet(self.jean["agent-electrabel"], self.elec.REQUEST, None)
        self.assertTrue(self.jean["agent-electrabel"].use_parent_address)
        self.assertListEqual(hp_v.getAllMessages(), [])
        om_v = ContextInformationViewlet(get_object(oid="reponse1", ptype="dmsoutgoingmail"), self.elec.REQUEST, None)
        self.assertListEqual(om_v.getAllMessages(), [])
        # removing street from electrabel org
        self.elec.street = None
        msgs = org_v.getAllMessages()
        self.assertEqual(len(msgs), 1)
        self.assertTrue(isinstance(msgs[0], PseudoMessage))
        self.assertIn("a des champs d'adresse vides: Rue", msgs[0].text.output)
        self.assertEqual(len(sorg_v.getAllMessages()), 1)  # suborganization has missing street too
        self.assertEqual(len(hp_v.getAllMessages()), 1)  # held position has missing street too
        self.assertEqual(len(om_v.getAllMessages()), 1)  # outgoing mail has missing street too
        # outgoing mail with approvers + an invalid sign/approve combination => warning banner
        login(self.portal, "siteadmin")
        pf = self.portal["contacts"]["personnel-folder"]
        om = sub_create(
            self.portal["outgoing-mail"],
            "dmsoutgoingmail",
            datetime.now(),
            "om-viewlet",
            title=u"Courrier sortant test",
            mail_type="courrier",
            treating_groups=self.portal["contacts"]["plonegroup-organization"]["direction-generale"]["grh"].UID(),
            sender=self.portal["contacts"]["jeancourant"]["agent-electrabel"].UID(),
            send_modes=u"post",
            signers=[
                {"number": 1, "signer": pf["dirg"]["directeur-general"].UID(),
                 "approvings": [u"_themself_"], "editor": True}
            ],
        )
        ct = self.portal["annexes_types"]["outgoing_dms_files"]["outgoing-dms-file"]
        with open("%s/batchimport/toprocess/outgoing-mail/Réponse salle.odt" % PRODUCT_DIR, "rb") as fo:
            afile = createContentInContainer(
                om,
                "dmsommainfile",
                id="file1",
                scan_id="012999900000900",
                file=NamedBlobFile(fo.read(), filename=u"Réponse salle.odt"),
                content_category=calculate_category_id(ct),
            )
        afile.to_sign, afile.to_approve = True, False  # eligible but not approved => invalid
        om_inv_v = ContextInformationViewlet(om, self.elec.REQUEST, None)
        combo = [m for m in om_inv_v.getAllMessages() if u"a une combinaison invalide signature / approbation" in m.text.output]
        self.assertEqual(len(combo), 1)
        self.assertTrue(isinstance(combo[0], PseudoMessage))
        afile.to_approve = True  # valid combination now => no banner
        combo = [m for m in om_inv_v.getAllMessages() if u"a une combinaison invalide signature / approbation" in m.text.output]
        self.assertEqual(combo, [])
        # render() wraps the (possibly empty) banner in an AJAX-refreshable container
        om_inv_v.index = lambda: u"BODY"
        self.assertEqual(om_inv_v.render(), u'<div id="dms-context-messages">BODY</div>')
        # same banner on a sign request
        request, files = create_sign_request(self.portal, oid="sr-viewlet")
        files[0].to_approve = False  # to_sign but not approved => invalid
        sr_v = ContextInformationViewlet(request, self.elec.REQUEST, None)
        combo = [m for m in sr_v.getAllMessages() if u"a une combinaison invalide signature / approbation" in m.text.output]
        self.assertEqual(len(combo), 1)


class TestImioAcroformErrorsViewlet(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        login(self.portal, "siteadmin")

    def test_errors(self):
        """Before signing, the files to sign are checked against the signers and seal of their mail,
        on the mail and on the file, with their stored tags. From then on, against their session."""
        omail, afile = create_om_with_tags(self.portal, "omail-acroform-viewlet", tag_ids=(1,), nb_signers=2)

        def errors(context):
            return ImioAcroformErrorsViewlet(context, self.portal.REQUEST, None, None).errors

        expected = OrderedDict([(afile.UID(), (afile, [u"La balise de signature de Signer2 est manquante."]))])
        self.assertEqual(errors(omail), expected)
        # --- only the file title is displayed, without link ---
        html = ImioAcroformErrorsViewlet(omail, self.portal.REQUEST, None, None).index()
        self.assertIn(u"<li>La balise de signature de Signer2 est manquante: \xab {} \xbb</li>".format(afile.Title()), html)
        self.assertNotIn(u"<a ", html)
        self.assertEqual(errors(afile), expected)
        # --- the stored tags are used, updated when the file is modified ---
        afile.file = odt_with_tags(1, 2)
        self.assertEqual(errors(omail), expected)
        notify(ObjectModifiedEvent(afile))
        self.assertEqual(errors(omail), OrderedDict())
        # --- once the mail left the states before signing, only its sessions are checked ---
        afile.file = odt_with_tags(1)
        notify(ObjectModifiedEvent(afile))
        self.assertEqual(len(errors(omail)), 1)
        api.content.transition(obj=omail, transition="mark_as_sent")
        self.assertEqual(errors(omail), OrderedDict())
        self.assertEqual(errors(afile), OrderedDict())
        # --- a file of an incoming mail: only its sessions are checked ---
        imail = get_object(oid="courrier1", ptype="dmsincomingmail")
        self.assertEqual(errors(imail.objectValues()[0]), OrderedDict())
        # --- without electronic signature, nothing is checked, even the sessions ---
        omail, afile = create_om_with_tags(self.portal, "omail-acroform-no-esign", tag_ids=(1,), nb_signers=2,
                                           esign=False)
        with patch("imio.esign.browser.views.get_session_annotation") as mock_get_session_annotation:
            self.assertEqual(errors(omail), OrderedDict())
            self.assertEqual(errors(afile), OrderedDict())
            self.assertEqual(errors(imail.objectValues()[0]), OrderedDict())
        self.assertFalse(mock_get_session_annotation.called)

    def test_registration(self):
        """The viewlet is only registered on the signable files, the imio.esign one being unconfigured."""
        request = self.portal.REQUEST
        omail, afile = create_om_with_tags(self.portal, "omail-acroform-registration", tag_ids=(1,), nb_signers=1)
        appendix = createContentInContainer(omail, "dmsappendixfile", id="appendix")
        imail_file = get_object(oid="courrier1", ptype="dmsincomingmail").objectValues()[0]

        def viewlet(context):
            view = BrowserView(context, request)
            manager = queryMultiAdapter((context, request, view), IViewletManager, "plone.abovecontenttitle")
            return queryMultiAdapter((context, request, view, manager), IViewlet, "esign-acroform-errors")

        self.assertEqual(afile.portal_type, "dmsommainfile")
        self.assertIsInstance(viewlet(afile), ImioAcroformErrorsViewlet)
        self.assertIsInstance(viewlet(appendix), ImioAcroformErrorsViewlet)
        self.assertIsInstance(viewlet(omail), ImioAcroformErrorsViewlet)
        self.assertEqual(imail_file.portal_type, "dmsmainfile")  # an IAnnex
        self.assertIsNone(viewlet(imail_file))


class TestSignersOrderViewlets(unittest.TestCase):
    """imio.esign signers order viewlets, as registered on held positions, persons and the personnel dashboard."""

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        self.request = self.layer["request"]
        login(self.layer["app"], "admin")
        self.portal.portal_setup.runImportStepFromProfile(
            "profile-imio.dms.mail:singles", "imiodmsmail-activate-om-signing", run_dependencies=False
        )
        # the examples step enforces a signers order: start without it
        set_esign_registry_enforce_signers_order(False)
        set_esign_registry_signers_order([])
        alsoProvides(self.request, IImioEsignLayer)
        self.pf = self.portal["contacts"]["personnel-folder"]
        self.dirg_hp = self.pf["dirg"]["directeur-general"]
        self.bm_hp = self.pf["bourgmestre"]["bourgmestre"]

    def _unordered(self, context):
        """Values listed by the registered signers order viewlet on context."""
        view = BrowserView(context, self.request)
        manager = queryMultiAdapter((context, self.request, view), IViewletManager, "plone.abovecontenttitle")
        viewlet = queryMultiAdapter((context, self.request, view, manager), IViewlet, "imio.esign.signers-order")
        viewlet.update()
        return [term.value for term in viewlet.terms]

    def test_signers_order_viewlets(self):
        # order not enforced: nothing
        self.assertEqual(self._unordered(self.pf), [])
        set_esign_registry_enforce_signers_order(True)
        # held position: itself; person: its held positions; personnel dashboard: all
        self.assertEqual(self._unordered(self.dirg_hp), [self.dirg_hp.UID()])
        self.assertEqual(self._unordered(self.pf["bourgmestre"]), [self.bm_hp.UID()])
        self.assertEqual(self._unordered(self.pf), [self.dirg_hp.UID(), self.bm_hp.UID()])
        # ordered held positions are not listed anymore
        set_esign_registry_signers_order([self.dirg_hp.UID()])
        self.assertEqual(self._unordered(self.dirg_hp), [])
        self.assertEqual(self._unordered(self.pf["dirg"]), [])
        self.assertEqual(self._unordered(self.pf), [self.bm_hp.UID()])
