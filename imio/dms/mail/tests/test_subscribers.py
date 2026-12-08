# -*- coding: utf-8 -*-
from collective.contact.plonegroup.config import get_registry_functions
from collective.contact.plonegroup.config import get_registry_organizations
from collective.contact.plonegroup.config import set_registry_functions
from collective.contact.plonegroup.config import set_registry_organizations
from collective.dms.mailcontent.dmsmail import internalReferenceOutgoingMailDefaultValue
from collective.dms.scanbehavior.behaviors.behaviors import IScanFields
from collective.iconifiedcategory.utils import calculate_category_id
from collective.wfadaptations.api import add_applied_adaptation
from datetime import datetime
from imio.dms.mail import _tr
from imio.dms.mail import CREATING_GROUP_SUFFIX
from imio.dms.mail import get_empty_signers_value
from imio.dms.mail import PRODUCT_DIR
from imio.dms.mail.adapters import OMApprovalAdapter
from imio.dms.mail.content.behaviors import ISigningBehavior
from imio.dms.mail.content.behaviors import ISignRequestSigningBehavior
from imio.dms.mail.content.behaviors import IUsagesBehavior
from imio.dms.mail.interfaces import IOMApproval
from imio.dms.mail.interfaces import ISignRequestApproval
from imio.dms.mail.subscribers import dmsoutgoingmail_transition
from imio.dms.mail.subscribers import fill_categories_from_folders
from imio.dms.mail.subscribers import i_annex_removed
from imio.dms.mail.subscribers import reindex_person_usages
from imio.dms.mail.subscribers import sign_request_transition
from imio.dms.mail.testing import create_sign_request
from imio.dms.mail.testing import DMSMAIL_INTEGRATION_TESTING
from imio.dms.mail.tests.utils import create_om_with_tags
from imio.dms.mail.tests.utils import odt_with_tags
from imio.dms.mail.utils import acroform_errors
from imio.dms.mail.utils import DummyView
from imio.dms.mail.utils import sub_create
from imio.dms.mail.vocabularies import AssignedUsersWithDeactivatedVocabulary
from imio.esign import events as esign_events
from imio.esign.config import get_esign_registry_signers_order
from imio.esign.config import set_esign_registry_file_url
from imio.esign.config import set_esign_registry_signers_order
from imio.esign.utils import get_session_annotation
from imio.esign.utils import remove_files_from_session
from imio.helpers import EMPTY_STRING
from imio.helpers import EMPTY_TITLE
from imio.helpers.content import get_object
from imio.helpers.content import get_vocab
from imio.helpers.content import get_vocab_values
from imio.helpers.content import uuidToObject
from imio.helpers.test_helpers import ImioTestHelpers
from io import BytesIO
from mock import Mock
from mock import patch
from plone import api
from plone.app.controlpanel.events import ConfigurationChangedEvent
from plone.app.dexterity.behaviors.metadata import IBasic
from plone.app.testing import TEST_USER_ID
from plone.app.users.browser.personalpreferences import UserDataConfiglet
from plone.dexterity.utils import createContentInContainer
from plone.namedfile.file import NamedBlobFile
from Products.CMFPlone.utils import safe_unicode
from Products.statusmessages.interfaces import IStatusMessage
from z3c.relationfield import RelationValue
from zExceptions import Redirect
from zope.annotation import IAnnotations
from zope.component import getGlobalSiteManager
from zope.component import getUtility
from zope.interface import Interface
from zope.interface import Invalid
from zope.intid import IIntIds
from zope.lifecycleevent import Attributes
from zope.lifecycleevent import modified
from zope.lifecycleevent import ObjectModifiedEvent
from zope.lifecycleevent import ObjectRemovedEvent

import unittest
import zope.event


class TestSubscribers(unittest.TestCase, ImioTestHelpers):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        self.change_user("siteadmin")
        self.intids = getUtility(IIntIds)
        self.imail = sub_create(
            self.portal["incoming-mail"],
            "dmsincomingmail",
            datetime.now(),
            "c1",
            **{
                "sender": [RelationValue(self.intids.getId(self.portal.contacts["electrabel"]))],
                "mail_type": u"courrier",
                "title": u"title",
            }
        )
        self.omf = self.portal["outgoing-mail"]
        self.pgof = self.portal["contacts"]["plonegroup-organization"]
        self.pf = self.portal["contacts"]["personnel-folder"]

    def test_i_annex_created(self):
        # an annex left without a title takes the file name, without its extension (DMS-1217, DMS-605)
        annex = createContentInContainer(self.imail, "dmsappendixfile",
                                         file=NamedBlobFile("pdf", filename=u"Ma pièce.pdf"))
        self.assertEqual(annex.title, u"Ma pièce")
        # a title given by the user is kept
        titled = createContentInContainer(self.imail, "dmsappendixfile", title=u"CV",
                                          file=NamedBlobFile("pdf", filename=u"Ma pièce.pdf"))
        self.assertEqual(titled.title, u"CV")
        # a file name without extension is kept as is
        noext = createContentInContainer(self.imail, "dmsappendixfile",
                                         file=NamedBlobFile("pdf", filename=u"README"))
        self.assertEqual(noext.title, u"README")
        # an annex without file does not break
        nofile = createContentInContainer(self.imail, "dmsappendixfile", title=u"No file")
        self.assertEqual(nofile.title, u"No file")

    def test_item_copied(self):
        # check if protection markers are removed from copied item
        source = self.portal["templates"]["om"]["main"]
        self.assertFalse(source.restrictedTraverse("@@various-utils").is_unprotected())
        copied = api.content.copy(source, self.portal["templates"]["om"], "copied_id")
        self.assertIn("copied_id", self.portal["templates"]["om"])
        self.assertTrue(copied.restrictedTraverse("@@various-utils").is_unprotected())
        # check if om folder cannot be pasted
        self.assertRaises(Redirect, api.content.copy, self.portal["templates"]["om"], self.portal["templates"], "new")

    def test_item_moved(self):
        source = self.portal["templates"]["om"]["main"]
        copied = api.content.copy(source, self.portal["templates"]["om"], "copied_id")
        self.assertIn("copied_id", self.portal["templates"]["om"])
        # cannot move or delete a protected object
        self.assertRaises(Redirect, api.content.delete, obj=source, check_linkintegrity=False)
        self.assertRaises(Redirect, api.content.move, source, self.portal["templates"]["om"]["common"])
        # cannot rename a protected object
        self.assertRaises(Redirect, api.content.rename, source, "new_id")
        # can rename an unprotected
        copied = api.content.rename(copied, "new_id")
        self.assertEqual(copied.id, "new_id")
        # can delete an unprotected
        api.content.delete(obj=copied, check_linkintegrity=False)
        self.assertNotIn("new_id", self.portal["templates"]["om"])

    def test_dmsdocument_added(self):
        # we add an im with contact list
        orgs = get_registry_organizations()
        cl = self.portal.contacts["contact-lists-folder"]["common"]["list-agents-swde"]
        imail1 = sub_create(
            self.portal["incoming-mail"],
            "dmsincomingmail",
            datetime.now(),
            "id1",
            **{"title": u"IMail1", "treating_groups": orgs[0], "sender": [RelationValue(self.intids.getId(cl))]}
        )
        self.assertEqual(len(imail1.sender), 2)
        self.assertFalse(hasattr(imail1, "creating_group"))
        # we activate imail group encoder
        api.portal.set_registry_record("imio.dms.mail.browser.settings.IImioDmsMailConfig.imail_group_encoder", True)
        functions = get_registry_functions()
        functions[-1]["fct_orgs"] = [orgs[0], orgs[2]]
        set_registry_functions(functions)  # set contributor local roles
        api.group.add_user(groupname="{}_{}".format(orgs[0], CREATING_GROUP_SUFFIX), username="chef")  # dg
        api.group.add_user(groupname="{}_{}".format(orgs[2], CREATING_GROUP_SUFFIX), username="agent")  # dg/grh
        imail2 = sub_create(self.portal["incoming-mail"], "dmsincomingmail", datetime.now(), "id2")
        self.assertEqual(imail2.creating_group, orgs[0])  # user not in groups, take the first value
        self.change_user("agent")
        imail3 = sub_create(self.portal["incoming-mail"], "dmsincomingmail", datetime.now(), "id3")
        self.assertEqual(imail3.creating_group, orgs[2])
        self.change_user("chef")
        imail4 = sub_create(self.portal["incoming-mail"], "dmsincomingmail", datetime.now(), "id4")
        self.assertEqual(imail4.creating_group, orgs[0])
        # classification categories are filled from the folder when option is activated
        self.change_user("siteadmin")
        api.portal.set_registry_record(
            "imio.dms.mail.browser.settings.IImioDmsMailConfig.classification_categories_from_folders", True
        )
        folder = api.content.find(portal_type="ClassificationFolder", sort_on="getObjPositionInParent")[0].getObject()
        imail5 = sub_create(self.portal["incoming-mail"], "dmsincomingmail", datetime.now(), "id5",
                            **{"classification_folders": [folder.UID()]})
        self.assertListEqual(imail5.classification_categories, folder.classification_categories)

    def test_dmsdocument_modified(self):
        # owner changing test
        orgs = get_registry_organizations()
        with api.env.adopt_user(username="scanner"):
            imail = sub_create(
                self.portal["incoming-mail"],
                "dmsincomingmail",
                datetime.now(),
                "my-id",
                **{"title": u"IMail created by scanner", "treating_groups": orgs[0]}
            )
            dfile = createContentInContainer(imail, "dmsmainfile", **{"title": "File created by scanner"})
        self.assertEquals(imail.Creator(), "scanner")
        self.assertEquals(imail.owner_info()["id"], "scanner")
        self.assertEquals(imail.get_local_roles_for_userid("scanner"), ("Owner",))
        self.assertEquals(dfile.Creator(), "scanner")
        self.assertEquals(dfile.owner_info()["id"], "scanner")
        self.assertEquals(dfile.get_local_roles_for_userid("scanner"), ("Owner",))
        with api.env.adopt_user(username="encodeur"):
            imail.setTitle("IMail modified by encodeur")
            zope.event.notify(ObjectModifiedEvent(imail))
        self.assertEquals(imail.Creator(), "encodeur")
        self.assertEquals(imail.owner_info()["id"], "encodeur")
        self.assertEquals(imail.get_local_roles_for_userid("encodeur"), ("Owner",))
        self.assertEquals(imail.get_local_roles_for_userid("scanner"), ())
        self.assertEquals(dfile.Creator(), "encodeur")
        self.assertEquals(dfile.owner_info()["id"], "encodeur")
        self.assertEquals(dfile.get_local_roles_for_userid("encodeur"), ("Owner",))
        self.assertEquals(dfile.get_local_roles_for_userid("scanner"), ())
        # tasks update test
        task1 = api.content.create(container=imail, type="task", title="task1", id="t1", assigned_group=orgs[1])
        self.assertListEqual(task1.parents_assigned_groups, [orgs[0]])
        task2 = api.content.create(container=task1, type="task", title="task2", id="t2", assigned_group=orgs[2])
        self.assertListEqual(task2.parents_assigned_groups, [orgs[0], orgs[1]])
        imail.treating_groups = orgs[4]
        zope.event.notify(ObjectModifiedEvent(imail, Attributes(Interface, "treating_groups")))
        self.assertListEqual(task1.parents_assigned_groups, [orgs[4]])
        self.assertListEqual(task2.parents_assigned_groups, [orgs[4], orgs[1]])
        # treating_groups change on service validation state is tested in test_wfadaptations_imservicevalidation...
        # classification categories are filled from the folder when option is activated
        api.portal.set_registry_record(
            "imio.dms.mail.browser.settings.IImioDmsMailConfig.classification_categories_from_folders", True
        )
        folder = api.content.find(portal_type="ClassificationFolder", sort_on="getObjPositionInParent")[0].getObject()
        imail.classification_folders = [folder.UID()]
        zope.event.notify(ObjectModifiedEvent(imail))
        self.assertListEqual(imail.classification_categories, folder.classification_categories)

    def test_fill_categories_from_folders(self):
        folders = [b.getObject() for b in api.content.find(portal_type="ClassificationFolder",
                                                           sort_on="getObjPositionInParent")]
        cat1 = folders[0].classification_categories[0]
        cat2 = folders[2].classification_categories[0]
        self.assertNotEqual(cat1, cat2)
        self.imail.classification_folders = [folders[0].UID()]
        # option deactivated by default: nothing is done
        fill_categories_from_folders(self.imail)
        self.assertIsNone(getattr(self.imail, "classification_categories", None))
        api.portal.set_registry_record(
            "imio.dms.mail.browser.settings.IImioDmsMailConfig.classification_categories_from_folders", True
        )
        # no folder: nothing is done
        self.imail.classification_folders = None
        fill_categories_from_folders(self.imail)
        self.assertIsNone(getattr(self.imail, "classification_categories", None))
        # folder categories are set and indexed
        self.imail.classification_folders = [folders[0].UID()]
        fill_categories_from_folders(self.imail)
        self.assertListEqual(self.imail.classification_categories, [cat1])
        self.assertEqual(len(api.content.find(UID=self.imail.UID(), classification_categories=cat1)), 1)
        # existing categories are kept
        self.imail.classification_folders = [folders[2].UID()]
        fill_categories_from_folders(self.imail)
        self.assertListEqual(self.imail.classification_categories, [cat1])
        # multiple folders: categories are merged without duplicates
        self.imail.classification_categories = []
        self.imail.classification_folders = [folders[0].UID(), folders[1].UID(), folders[2].UID()]
        fill_categories_from_folders(self.imail)
        self.assertListEqual(self.imail.classification_categories, [cat1, cat2])
        # subfolder own categories are used, not its parent ones
        subfolder = folders[0].objectValues()[0]
        subfolder.classification_categories = [cat2]
        self.imail.classification_categories = []
        self.imail.classification_folders = [subfolder.UID()]
        fill_categories_from_folders(self.imail)
        self.assertListEqual(self.imail.classification_categories, [cat2])
        # subfolder without categories: parent ones are used
        subfolder.classification_categories = []
        self.imail.classification_categories = []
        fill_categories_from_folders(self.imail)
        self.assertListEqual(self.imail.classification_categories, [cat1])

    def test_dmsincomingmail_transition(self):
        self.assertEqual(api.content.get_state(self.imail), "created")
        self.imail.treating_groups = get_registry_organizations()[1]  # direction-generale secretariat
        api.content.transition(self.imail, "propose_to_agent")
        self.change_user("agent")
        self.assertIsNone(self.imail.assigned_user)
        api.content.transition(self.imail, "close")
        self.assertEqual(self.imail.assigned_user, "agent")

    def test_correct_to_print(self):
        """to_print is auto-derived: main files follow (not esign), appendix always False."""
        omail = sub_create(
            self.portal["outgoing-mail"], "dmsoutgoingmail", datetime.now(),
            "omail-tp-test",
            title=u"To print test",
            treating_groups=self.pgof["direction-generale"].UID(),
            mail_type=u"courrier",
        )
        ct = self.portal["annexes_types"]["outgoing_dms_files"]["outgoing-dms-file"]
        filename = u"Réponse salle.odt"

        def _add(portal_type, oid, esign):
            omail.esign = esign
            with open("%s/batchimport/toprocess/outgoing-mail/%s" % (PRODUCT_DIR, filename), "rb") as fo:
                file_obj = NamedBlobFile(fo.read(), filename=filename)
            return createContentInContainer(
                omail, portal_type, id=oid, file=file_obj,
                content_category=calculate_category_id(ct),
            )

        # GED main, esign off -> to_print True
        main_off = _add("dmsommainfile", "main-off", False)
        self.assertTrue(main_off.to_print)
        # GED main, esign on -> to_print False
        main_on = _add("dmsommainfile", "main-on", True)
        self.assertFalse(main_on.to_print)
        # appendix, esign off -> always False
        app_off = _add("dmsappendixfile", "app-off", False)
        self.assertFalse(app_off.to_print)
        # appendix, esign on -> always False
        app_on = _add("dmsappendixfile", "app-on", True)
        self.assertFalse(app_on.to_print)
        # 'to_be_printed_activated' gate: a main that would be to_print (esign off)
        # stays False when its category group has printing deactivated
        group = self.portal["annexes_types"]["outgoing_dms_files"]
        group.to_be_printed_activated = False
        try:
            gated_main = _add("dmsommainfile", "main-gated", False)
            self.assertFalse(gated_main.to_print)
        finally:
            group.to_be_printed_activated = True

    def test_dmsoutgoingmail_transition(self):
        def make_event(transition_id=None):
            event = Mock()
            if transition_id is None:
                event.transition = None
            else:
                event.transition = Mock()
                event.transition.id = transition_id
            return event

        omail = sub_create(
            self.portal["outgoing-mail"], "dmsoutgoingmail", datetime.now(),
            "omail-tr-test",
            title=u"Transition test",
            treating_groups=self.pgof["direction-generale"].UID(),
            mail_type=u"courrier",
        )
        request = self.portal.REQUEST

        # Branch A: mark_as_sent sets outgoing_date
        # A1: no transition → no effect
        dmsoutgoingmail_transition(omail, make_event())
        self.assertIsNone(omail.outgoing_date)

        # A2: unrelated transition → no effect
        dmsoutgoingmail_transition(omail, make_event("set_scanned"))
        self.assertIsNone(omail.outgoing_date)

        # A3: mark_as_sent with outgoing_date=None → sets it
        dmsoutgoingmail_transition(omail, make_event("mark_as_sent"))
        self.assertIsNotNone(omail.outgoing_date)

        # A4: mark_as_sent with outgoing_date already set → no overwrite
        orig_date = datetime(2020, 1, 1)
        omail.outgoing_date = orig_date
        dmsoutgoingmail_transition(omail, make_event("mark_as_sent"))
        self.assertEqual(omail.outgoing_date, orig_date)

        # Branch B: propose_to_approve → calls start_approval_process
        with patch.object(OMApprovalAdapter, "start_approval_process") as mock_start:
            dmsoutgoingmail_transition(omail, make_event("propose_to_approve"))
            mock_start.assert_called_once_with()

        # a dmsommainfile inside omail, used by the seal branch below
        ct = self.portal["annexes_types"]["outgoing_dms_files"]["outgoing-dms-file"]
        filename = u"Réponse salle.odt"
        with open("%s/batchimport/toprocess/outgoing-mail/%s" % (PRODUCT_DIR, filename), "rb") as fo:
            file_obj = NamedBlobFile(fo.read(), filename=filename)
        afile = createContentInContainer(
            omail, "dmsommainfile", id="test-odt",
            file=file_obj,
            content_category=calculate_category_id(ct),
        )

        # Branch D: seal only (seal and esign without real signer) → files directly sent to a seal session

        # D0: seal with real signers → seal block skipped (the session is created after approvals)
        omail.esign = True
        omail.seal = True
        omail.signers = [{"signer": self.pf["dirg"]["directeur-general"].UID(), "approvings": [u"_themself_"],
                          "number": 1, "editor": False}]
        with patch("imio.dms.mail.subscribers.OMApprovalAdapter") as MockAdapter:
            dmsoutgoingmail_transition(omail, make_event("propose_to_be_signed"))
            MockAdapter.assert_not_called()
        omail.signers = get_empty_signers_value()

        # D1: seal=False → OMApprovalAdapter never instantiated
        omail.seal = False
        with patch("imio.dms.mail.subscribers.OMApprovalAdapter") as MockAdapter:
            dmsoutgoingmail_transition(omail, make_event("propose_to_be_signed"))
            MockAdapter.assert_not_called()
        omail.seal = True

        # D2: file filter — to_sign=True files are added, to_sign=False are not
        ct = self.portal["annexes_types"]["outgoing_dms_files"]["outgoing-dms-file"]
        filename = u"Réponse salle.odt"
        with open("%s/batchimport/toprocess/outgoing-mail/%s" % (PRODUCT_DIR, filename), "rb") as fo:
            file_obj2 = NamedBlobFile(fo.read(), filename=filename)
        afile2 = createContentInContainer(
            omail, "dmsommainfile", id="test-odt2",
            file=file_obj2,
            content_category=calculate_category_id(ct),
        )
        afile2.to_sign = True
        afile.to_sign = False  # category defaults to True; explicitly disable

        with patch("imio.dms.mail.subscribers.OMApprovalAdapter") as MockAdapter:
            mock_approval = Mock()
            MockAdapter.return_value = mock_approval
            mock_approval.add_mail_files_to_session.return_value = (False, u"No files")
            dmsoutgoingmail_transition(omail, make_event("propose_to_be_signed"))
            self.assertEqual(mock_approval.add_file_to_approval.call_count, 1)
            self.assertEqual(mock_approval.add_file_to_approval.call_args[0][0], afile2.UID())
            IStatusMessage(request).show()  # consume messages

        # D3: (False, msg) → exactly 1 error message with correct content, no second message
        with patch("imio.dms.mail.subscribers.OMApprovalAdapter") as MockAdapter:
            mock_approval = Mock()
            MockAdapter.return_value = mock_approval
            mock_approval.add_mail_files_to_session.return_value = (False, u"No files")
            dmsoutgoingmail_transition(omail, make_event("propose_to_be_signed"))
            msgs = IStatusMessage(request).show()
            self.assertEqual(len(msgs), 1)
            self.assertEqual(msgs[0].type, u"error")
            self.assertEqual(msgs[0].message, u"No files")

        # D4: (True, msg), no seal code only → info + "Seal code" error, ExternalSessionCreateView not called
        with patch("imio.dms.mail.subscribers.OMApprovalAdapter") as MockAdapter:
            mock_approval = Mock()
            MockAdapter.return_value = mock_approval
            mock_approval.add_mail_files_to_session.return_value = (True, u"1 file added")
            with patch("imio.dms.mail.subscribers.get_esign_registry_seal_code", return_value=None):
                with patch("imio.dms.mail.subscribers.get_esign_registry_seal_email", return_value=u"sign@example.com"):
                    with patch("imio.dms.mail.subscribers.ExternalSessionCreateView") as MockESV:
                        dmsoutgoingmail_transition(omail, make_event("propose_to_be_signed"))
                        MockESV.assert_not_called()
            msgs = IStatusMessage(request).show()
            self.assertEqual(len(msgs), 2)
            self.assertEqual(msgs[0].type, u"info")
            self.assertEqual(msgs[0].message, u"1 file added")
            self.assertEqual(msgs[1].type, u"error")
            self.assertIn(u"cachet", msgs[1].message)  # French: "Le code du cachet électronique..."

        # D5: both seal code and email missing → info + 2 errors
        with patch("imio.dms.mail.subscribers.OMApprovalAdapter") as MockAdapter:
            mock_approval = Mock()
            MockAdapter.return_value = mock_approval
            mock_approval.add_mail_files_to_session.return_value = (True, u"1 file added")
            with patch("imio.dms.mail.subscribers.get_esign_registry_seal_code", return_value=None):
                with patch("imio.dms.mail.subscribers.get_esign_registry_seal_email", return_value=None):
                    with patch("imio.dms.mail.subscribers.ExternalSessionCreateView") as MockESV:
                        dmsoutgoingmail_transition(omail, make_event("propose_to_be_signed"))
                        MockESV.assert_not_called()
            msgs = IStatusMessage(request).show()
            self.assertEqual(len(msgs), 3)
            self.assertEqual(msgs[0].type, u"info")
            self.assertEqual(msgs[1].type, u"error")
            self.assertIn(u"cachet", msgs[1].message)
            self.assertEqual(msgs[2].type, u"error")
            self.assertIn(u"email", msgs[2].message.lower())

        # D6: (True, msg), seal code present but no seal email → info + "Seal email" error
        with patch("imio.dms.mail.subscribers.OMApprovalAdapter") as MockAdapter:
            mock_approval = Mock()
            MockAdapter.return_value = mock_approval
            mock_approval.add_mail_files_to_session.return_value = (True, u"1 file added")
            with patch("imio.dms.mail.subscribers.get_esign_registry_seal_code", return_value=u"1234"):
                with patch("imio.dms.mail.subscribers.get_esign_registry_seal_email", return_value=None):
                    with patch("imio.dms.mail.subscribers.ExternalSessionCreateView") as MockESV:
                        dmsoutgoingmail_transition(omail, make_event("propose_to_be_signed"))
                        MockESV.assert_not_called()
            msgs = IStatusMessage(request).show()
            self.assertEqual(len(msgs), 2)
            self.assertEqual(msgs[0].type, u"info")
            self.assertEqual(msgs[1].type, u"error")
            self.assertIn(u"email", msgs[1].message.lower())  # "Seal email must be defined..."

        # D7: (True, msg), both seal code and email present → ExternalSessionCreateView called, 1 info message
        with patch("imio.dms.mail.subscribers.OMApprovalAdapter") as MockAdapter:
            mock_approval = Mock()
            MockAdapter.return_value = mock_approval
            mock_approval.add_mail_files_to_session.return_value = (True, u"1 file added")
            mock_approval.session_ids = [u"session-abc"]
            with patch("imio.dms.mail.subscribers.get_esign_registry_seal_code", return_value=u"1234"):
                with patch("imio.dms.mail.subscribers.get_esign_registry_seal_email", return_value=u"sign@example.com"):
                    with patch("imio.dms.mail.subscribers.ExternalSessionCreateView") as MockESV:
                        mock_esv_instance = Mock()
                        MockESV.return_value = mock_esv_instance
                        dmsoutgoingmail_transition(omail, make_event("propose_to_be_signed"))
                        MockESV.assert_called_once_with(omail, omail.REQUEST)
                        mock_esv_instance.assert_called_once_with(session_id=u"session-abc")
            msgs = IStatusMessage(request).show()
            self.assertEqual(len(msgs), 1)
            self.assertEqual(msgs[0].type, u"info")
            self.assertEqual(msgs[0].message, u"1 file added")

    def test_dmsoutgoingmail_modified_signer_rules(self):
        dirg = self.pf["dirg"]
        dirg_hp = dirg["directeur-general"]
        bourgmestre = self.pf["bourgmestre"]
        bourgmestre_hp = bourgmestre["bourgmestre"]
        rk = "imio.dms.mail.browser.settings.IImioDmsMailConfig.omail_signer_rules"
        omail = sub_create(
            self.portal["outgoing-mail"],
            "dmsoutgoingmail",
            datetime.now(),
            "my-id",
            title="My title",
            description="Description",
            send_modes=["post"],
            treating_groups=self.pgof["direction-generale"].UID(),
            mail_type="courrier",
        )

        # Test no rules
        omail.signers = None
        api.portal.set_registry_record(rk, [])
        modified(omail)
        self.assertListEqual(
            omail.signers, [{"signer": u"_empty_", "approvings": [u"_empty_"], "number": 1, "editor": False}]
        )

        # Test treating groups
        omail.signers = None
        api.portal.set_registry_record(
            rk,
            [
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": True,
                    "number": 1,
                    "treating_groups": [self.pgof["direction-generale"].UID()],
                    "send_modes": [],
                    "signer": bourgmestre_hp.UID(),
                    "editor": False,
                }
            ],
        )
        modified(omail)
        self.assertEqual(
            omail.signers, [{"signer": bourgmestre_hp.UID(), "approvings": [u"_empty_"], "number": 1, "editor": False}]
        )

        omail.signers = None
        api.portal.set_registry_record(
            rk,
            [
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": True,
                    "number": 1,
                    "treating_groups": [self.pgof["direction-financiere"].UID()],
                    "send_modes": [],
                    "signer": bourgmestre_hp.UID(),
                    "editor": True,
                }
            ],
        )
        modified(omail)
        self.assertEqual(
            omail.signers, [{"signer": u"_empty_", "approvings": [u"_empty_"], "number": 1, "editor": False}]
        )

        # Test mail types
        omail.signers = None
        api.portal.set_registry_record(
            rk,
            [
                {
                    "tal_condition": None,
                    "mail_types": ["courrier"],
                    "approvings": [u"_empty_"],
                    "esign": True,
                    "number": 1,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": bourgmestre_hp.UID(),
                    "editor": False,
                }
            ],
        )
        modified(omail)
        self.assertEqual(
            omail.signers, [{"signer": bourgmestre_hp.UID(), "approvings": [u"_empty_"], "number": 1, "editor": False}]
        )

        omail.signers = None
        api.portal.set_registry_record(
            "imio.dms.mail.browser.settings.IImioDmsMailConfig.omail_types",
            [
                {"dtitle": u"Courrier", "active": True, "value": u"courrier"},
                {"dtitle": u"Type 2", "active": True, "value": u"type2"},
            ],
        )
        api.portal.set_registry_record(
            rk,
            [
                {
                    "tal_condition": None,
                    "mail_types": ["type2"],
                    "approvings": [u"_empty_"],
                    "esign": True,
                    "number": 1,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": bourgmestre_hp.UID(),
                    "editor": False,
                }
            ],
        )
        modified(omail)
        self.assertEqual(
            omail.signers, [{"signer": u"_empty_", "approvings": [u"_empty_"], "number": 1, "editor": False}]
        )

        # Test TAL condition
        omail.signers = None
        api.portal.set_registry_record(
            rk,
            [
                {
                    "tal_condition": u"python:True",
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": True,
                    "number": 1,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": bourgmestre_hp.UID(),
                    "editor": False,
                }
            ],
        )
        modified(omail)
        self.assertEqual(
            omail.signers, [{"signer": bourgmestre_hp.UID(), "approvings": [u"_empty_"], "number": 1, "editor": False}]
        )

        omail.signers = None
        api.portal.set_registry_record(
            rk,
            [
                {
                    "tal_condition": u"python:False",
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": True,
                    "number": 1,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": bourgmestre_hp.UID(),
                    "editor": False,
                }
            ],
        )
        modified(omail)
        self.assertEqual(
            omail.signers, [{"signer": u"_empty_", "approvings": [u"_empty_"], "number": 1, "editor": False}]
        )

        # Test skip number if already present
        omail.signers = None
        api.portal.set_registry_record(
            rk,
            [
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": True,
                    "number": 1,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": bourgmestre_hp.UID(),
                    "editor": False,
                },
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": True,
                    "number": 1,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": dirg_hp.UID(),
                    "editor": True,
                },
            ],
        )
        modified(omail)
        self.assertEqual(
            omail.signers, [{"signer": bourgmestre_hp.UID(), "approvings": [u"_empty_"], "number": 1, "editor": False}]
        )

        # Test seal (number 0)
        omail.signers = None
        api.portal.set_registry_record(
            rk,
            [
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": False,
                    "number": 0,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": u"_seal_",
                    "editor": False,
                },
            ],
        )
        self.assertFalse(omail.seal)
        modified(omail)
        self.assertTrue(omail.seal)
        self.assertTrue(omail.esign)  # a seal alone is an electronic signature
        self.assertEqual(
            omail.signers, [{"signer": u"_empty_", "approvings": [u"_empty_"], "number": 1, "editor": False}]
        )

        # Test sort signers
        omail.signers = None
        omail.seal = False  # a seal is a signing value: rules would not be applied
        api.portal.set_registry_record(
            rk,
            [
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": True,
                    "number": 2,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": bourgmestre_hp.UID(),
                    "editor": False,
                },
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": True,
                    "number": 1,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": dirg_hp.UID(),
                    "editor": True,
                },
            ],
        )
        modified(omail)
        self.assertEqual(
            omail.signers,
            [
                {"signer": dirg_hp.UID(), "approvings": [u"_empty_"], "number": 1, "editor": True},
                {"signer": bourgmestre_hp.UID(), "approvings": [u"_empty_"], "number": 2, "editor": False},
            ],
        )

        # Test duplicate signer
        omail.signers = None
        api.portal.set_registry_record(
            rk,
            [
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": True,
                    "number": 1,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": bourgmestre_hp.UID(),
                    "editor": False,
                },
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": True,
                    "number": 2,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": bourgmestre_hp.UID(),
                    "editor": False,
                },
            ],
        )
        with self.assertRaises(Invalid) as cm:
            modified(omail)
        self.assertEqual(
            cm.exception.message,
            u"You cannot have the same signer (${signer_title}) multiple times ! " u"You have to adapt the rules !",
        )

        params = {
            "position": RelationValue(
                self.intids.getId(self.portal["contacts"]["plonegroup-organization"]["college-communal"])
            ),
            "usages": ["signer"],
        }
        bourgmestre_hp2 = bourgmestre.invokeFactory("held_position", "directeur-general-college-communal-2", **params)
        bourgmestre_hp2 = bourgmestre[bourgmestre_hp2]
        modified(bourgmestre_hp2, Attributes(Interface, "usages"))  # interface behavior
        omail.signers = None
        api.portal.set_registry_record(
            rk,
            [
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": True,
                    "number": 1,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": bourgmestre_hp.UID(),
                    "editor": False,
                },
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": True,
                    "number": 2,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": bourgmestre_hp2.UID(),
                    "editor": False,
                },
            ],
        )
        with self.assertRaises(Invalid) as cm:
            modified(omail)
        self.assertEqual(
            cm.exception.message,
            u"You cannot have the same signer (${signer_title}) multiple times ! " u"You have to adapt the rules !",
        )

        # Test missing number
        omail.signers = None
        api.portal.set_registry_record(
            rk,
            [
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": True,
                    "number": 1,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": dirg_hp.UID(),
                    "editor": False,
                },
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": True,
                    "number": 3,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": bourgmestre_hp.UID(),
                    "editor": False,
                },
            ],
        )

        # Test seal + esign
        omail.signers = None
        api.portal.set_registry_record(
            rk,
            [
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": True,
                    "number": 0,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": u"_seal_",
                    "editor": False,
                },
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": True,
                    "number": 1,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": bourgmestre_hp.UID(),
                    "editor": False,
                },
            ],
        )
        modified(omail)
        self.assertTrue(omail.esign)
        self.assertEqual(
            omail.signers, [{"signer": bourgmestre_hp.UID(), "approvings": [u"_empty_"], "number": 1, "editor": False}]
        )

        omail.signers = None
        omail.seal = None
        omail.esign = None
        api.portal.set_registry_record(
            rk,
            [
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": False,
                    "number": 1,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": bourgmestre_hp.UID(),
                    "editor": False,
                },
            ],
        )
        modified(omail)
        self.assertFalse(omail.esign)
        self.assertEqual(
            omail.signers, [{"signer": bourgmestre_hp.UID(), "approvings": [u"_empty_"], "number": 1, "editor": False}]
        )

        omail.signers = None
        omail.seal = None
        omail.esign = None
        api.portal.set_registry_record(
            rk,
            [
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": True,
                    "number": 0,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": u"_seal_",
                    "editor": False,
                },
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": False,
                    "number": 1,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": bourgmestre_hp.UID(),
                    "editor": False,
                },
            ],
        )
        with self.assertRaises(Invalid) as cm:
            modified(omail)
        self.assertEqual(cm.exception.message, u"A seal can only be used with electronic signature !")
        # same result whatever the rules order
        api.portal.set_registry_record(rk, list(reversed(api.portal.get_registry_record(rk))))
        omail.signers = None
        omail.seal = False
        with self.assertRaises(Invalid):
            modified(omail)

        # seal and esign are reset before applying rules: esign comes from the rule
        omail.signers = None
        omail.seal = False
        omail.esign = True
        api.portal.set_registry_record(rk, [r for r in api.portal.get_registry_record(rk) if r["number"] == 1])
        modified(omail)
        self.assertFalse(omail.seal)
        self.assertFalse(omail.esign)
        # a seal is a signing value: rules are not applied, seal and esign are kept
        omail.signers = None
        omail.seal = omail.esign = True
        modified(omail)
        self.assertTrue(omail.seal)
        self.assertTrue(omail.esign)
        self.assertEqual(omail.signers, get_empty_signers_value())
        omail.seal = omail.esign = False

        # Test mail already has signers
        omail.signers = [
            {
                "signer": dirg_hp.UID(),
                "approvings": [u"_themself_", bourgmestre_hp.UID()],
                "number": 1,
                "editor": True,
            }
        ]
        api.portal.set_registry_record(
            rk,
            [
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": False,
                    "number": 1,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": bourgmestre_hp.UID(),
                    "editor": False,
                },
            ],
        )
        modified(omail)
        self.assertEqual(
            omail.signers,
            [
                {
                    "signer": dirg_hp.UID(),
                    "approvings": [u"_themself_", bourgmestre_hp.UID()],
                    "number": 1,
                    "editor": True,
                }
            ],
        )

        # Test duplicate approvings userids
        chef = self.pf["chef"]
        omail.signers = None
        api.portal.set_registry_record(
            rk,
            [
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [chef.UID()],
                    "esign": True,
                    "number": 1,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": dirg_hp.UID(),
                    "editor": True,
                },
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [chef.UID()],
                    "esign": True,
                    "number": 2,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": bourgmestre_hp.UID(),
                    "editor": False,
                },
            ],
        )
        with self.assertRaises(Invalid) as cm:
            modified(omail)
        self.assertEqual(
            cm.exception.message, u"L'utilisateur chef existe déjà dans les approbateurs lignes 1 <=> 2"
        )

        # Test signers have same email
        api.user.get("bourgmestre").setMemberProperties({"email": "duplicate@belleville.eb"})
        api.user.get("dirg").setMemberProperties({"email": "duplicate@belleville.eb"})
        omail.signers = None
        api.portal.set_registry_record(
            rk,
            [
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": True,
                    "number": 1,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": dirg_hp.UID(),
                    "editor": True,
                },
                {
                    "tal_condition": None,
                    "mail_types": [],
                    "approvings": [u"_empty_"],
                    "esign": True,
                    "number": 2,
                    "treating_groups": [],
                    "send_modes": [],
                    "signer": bourgmestre_hp.UID(),
                    "editor": False,
                },
            ],
        )
        with self.assertRaises(Invalid) as cm:
            modified(omail)
        self.assertEqual(cm.exception.message, u"Vous ne pouvez pas avoir le même email (duplicate@belleville.eb) "
                                               u"pour plusieurs signataires !")
        api.user.get("dirg").setMemberProperties({"email": "deduplicate@belleville.eb"})

        # Test mail in sent or to_be_signed states
        filepath = "%s/batchimport/toprocess/outgoing-mail/Réponse salle.odt" % PRODUCT_DIR
        with open(filepath, "rb") as fo:
            file_object = NamedBlobFile(fo.read(), filename=u"example.odt")
            createContentInContainer(omail, "dmsommainfile", id="1", title="Example", file=file_object)
        api.content.transition(omail, to_state="to_be_signed")
        omail.signers = None
        modified(omail)
        self.assertIsNone(omail.signers)

        api.content.transition(omail, to_state="sent")
        omail.signers = None
        modified(omail)
        self.assertIsNone(omail.signers)

    def test_dmsoutgoingmail_modified_signers_origin(self):
        rk_so = "imio.dms.mail.browser.settings.IImioDmsMailConfig.omail_signers_origin"
        dirg_hp = self.pf["dirg"]["directeur-general"]
        bourgmestre_hp = self.pf["bourgmestre"]["bourgmestre"]
        omail = sub_create(
            self.portal["outgoing-mail"],
            "dmsoutgoingmail",
            datetime.now(),
            "my-ts-id",
            title="Template Signers Test",
            description="Description",
            send_modes=["post"],
            treating_groups=self.pgof["direction-generale"].UID(),
            mail_type="courrier",
        )

        # Baseline: "rules" mode (default), default signer rules apply on creation
        self.assertEqual(len(omail.signers), 2)
        self.assertEqual(omail.signers[0]["signer"], dirg_hp.UID())
        self.assertEqual(omail.signers[1]["signer"], bourgmestre_hp.UID())

        # "template_first": signer rules are skipped and no value is set.
        api.portal.set_registry_record(rk_so, u"template_first")
        omail.signers = None
        modified(omail)
        self.assertIsNone(omail.signers)

        # Existing signers are preserved
        omail.signers = [{"number": 1, "signer": dirg_hp.UID(), "editor": True, "approvings": [u"_empty_"]}]
        modified(omail)
        self.assertEqual(len(omail.signers), 1)
        self.assertEqual(omail.signers[0]["signer"], dirg_hp.UID())

        # "rules_first": rules apply on creation (template is only a fallback at generation time)
        api.portal.set_registry_record(rk_so, u"rules_first")
        omail.signers = None
        modified(omail)
        self.assertEqual(len(omail.signers), 2)
        self.assertEqual(omail.signers[0]["signer"], dirg_hp.UID())
        self.assertEqual(omail.signers[1]["signer"], bourgmestre_hp.UID())

        # "rules" mode: rules apply again
        api.portal.set_registry_record(rk_so, u"rules")
        omail.signers = None
        modified(omail)
        self.assertEqual(len(omail.signers), 2)
        self.assertEqual(omail.signers[0]["signer"], dirg_hp.UID())
        self.assertEqual(omail.signers[1]["signer"], bourgmestre_hp.UID())
        # empty rules
        rk_osr = "imio.dms.mail.browser.settings.IImioDmsMailConfig.omail_signer_rules"
        api.portal.set_registry_record(rk_osr, [])
        omail.signers = None
        modified(omail)
        self.assertEqual(len(omail.signers), 1)
        self.assertEqual(omail.signers[0]["signer"], u"_empty_")

        # "rules_first": rules apply on creation (template is only a fallback at generation time)
        api.portal.set_registry_record(rk_so, u"rules_first")
        omail.signers = None
        modified(omail)
        self.assertFalse(omail.signers)

    def test_i_annex_added_signers_template_first(self):
        # In "template_first" mode, signers stay empty until the first template generation. When an
        # appendix or a manual main file is added before any template, the signer rules are applied here.
        rk_so = "imio.dms.mail.browser.settings.IImioDmsMailConfig.omail_signers_origin"
        rk_osr = "imio.dms.mail.browser.settings.IImioDmsMailConfig.omail_signer_rules"
        dirg_hp = self.pf["dirg"]["directeur-general"]
        bourgmestre_hp = self.pf["bourgmestre"]["bourgmestre"]
        api.portal.set_registry_record(rk_so, u"template_first")
        original_rules = api.portal.get_registry_record(rk_osr)
        omail = sub_create(
            self.omf,
            "dmsoutgoingmail",
            datetime.now(),
            "appendix-tf-id",
            title="Appendix First Test",
            description="Description",
            send_modes=["post"],
            treating_groups=self.pgof["direction-generale"].UID(),
            mail_type="courrier",
        )
        # template_first: no signer set yet
        self.assertFalse(omail.signers)

        # adding an appendix first applies the signer rules
        createContentInContainer(omail, "dmsappendixfile", id="appendix1", title="Appendix 1")
        self.assertEqual(len(omail.signers), 2)
        self.assertEqual(omail.signers[0]["signer"], dirg_hp.UID())
        self.assertEqual(omail.signers[1]["signer"], bourgmestre_hp.UID())

        # adding another appendix does not reset/recompute signers
        omail.signers = [{"number": 1, "signer": dirg_hp.UID(), "editor": True, "approvings": [u"_empty_"]}]
        createContentInContainer(omail, "dmsappendixfile", id="appendix2", title="Appendix 2")
        self.assertEqual(len(omail.signers), 1)
        self.assertEqual(omail.signers[0]["signer"], dirg_hp.UID())

        # when the rules produce nothing, an _empty_ placeholder is set (like _copy_template_signers does).
        api.portal.set_registry_record(rk_osr, [])
        omail2 = sub_create(
            self.omf,
            "dmsoutgoingmail",
            datetime.now(),
            "appendix-tf-id2",
            title="Appendix First Test 2",
            description="Description",
            send_modes=["post"],
            treating_groups=self.pgof["direction-generale"].UID(),
            mail_type="courrier",
        )
        createContentInContainer(omail2, "dmsappendixfile", id="appendix1", title="Appendix 1")
        self.assertEqual(omail2.signers, [{"number": 1, "signer": u"_empty_", "editor": False,
                                           "approvings": [u"_empty_"]}])

        # a manually added main file (not generated from a template) applies the signer rules too
        api.portal.set_registry_record(rk_osr, original_rules)
        omail3 = sub_create(
            self.omf,
            "dmsoutgoingmail",
            datetime.now(),
            "mainfile-tf-id3",
            title="Main File First Test 3",
            description="Description",
            send_modes=["post"],
            treating_groups=self.pgof["direction-generale"].UID(),
            mail_type="courrier",
        )
        self.assertFalse(omail3.signers)
        createContentInContainer(omail3, "dmsommainfile", id="main1", title="Main 1")
        self.assertEqual([s["signer"] for s in omail3.signers], [dirg_hp.UID(), bourgmestre_hp.UID()])

        # a scanned mail (no title) is left untouched: no signer and no modified event (amqp consumer)
        omail4 = sub_create(self.omf, "dmsoutgoingmail", datetime.now(), "scanned-tf-id4")
        createContentInContainer(omail4, "dmsommainfile", id="main1", title="Main 1")
        self.assertFalse(omail4.signers)

    def test_dmsoutgoingmail_modified_signer_substitutes(self):
        dirg = self.pf["dirg"]
        dirg_hp = dirg["directeur-general"]
        bourgmestre = self.pf["bourgmestre"]
        bourgmestre_hp = bourgmestre["bourgmestre"]
        rk_rules = "imio.dms.mail.browser.settings.IImioDmsMailConfig.omail_signer_rules"
        rk_subs = "imio.dms.mail.browser.settings.IImioDmsMailConfig.omail_signer_substitutes"
        omail = sub_create(
            self.portal["outgoing-mail"],
            "dmsoutgoingmail",
            datetime.now(),
            "my-sub-id",
            title="Substitute Test",
            description="Description",
            send_modes=["post"],
            treating_groups=self.pgof["direction-generale"].UID(),
            mail_type="courrier",
        )
        base_rule = {
            "number": 1,
            "signer": bourgmestre_hp.UID(),
            "esign": True,
            "approvings": [u"_empty_"],
            "editor": False,
            "treating_groups": [],
            "mail_types": [],
            "send_modes": [],
            "tal_condition": None,
        }

        # Test no substitutes -> original signer used
        omail.signers = None
        api.portal.set_registry_record(rk_rules, [base_rule])
        api.portal.set_registry_record(rk_subs, [])
        modified(omail)
        self.assertEqual(
            omail.signers, [{"signer": bourgmestre_hp.UID(), "approvings": [u"_empty_"], "number": 1, "editor": False}]
        )

        # Test substitute match -> substitute signer used (bourgmestre_hp -> dirg_hp)
        omail.signers = None
        api.portal.set_registry_record(rk_rules, [base_rule])
        api.portal.set_registry_record(
            rk_subs,
            [
                {
                    "absent_signer": bourgmestre_hp.UID(),
                    "substitute_signer": dirg_hp.UID(),
                    "valid_from": None,
                    "valid_until": None,
                }
            ],
        )
        modified(omail)
        self.assertEqual(
            omail.signers, [{"signer": dirg_hp.UID(), "approvings": [u"_empty_"], "number": 1, "editor": False}]
        )

        # First-match-wins: two substitutes for same absent_signer — first one applies
        omail.signers = None
        api.portal.set_registry_record(rk_rules, [base_rule])
        api.portal.set_registry_record(
            rk_subs,
            [
                {
                    "absent_signer": bourgmestre_hp.UID(),
                    "substitute_signer": dirg_hp.UID(),
                    "valid_from": None,
                    "valid_until": None,
                },
                {
                    "absent_signer": bourgmestre_hp.UID(),
                    "substitute_signer": bourgmestre_hp.UID(),  # different target, should be ignored
                    "valid_from": None,
                    "valid_until": None,
                },
            ],
        )
        modified(omail)
        self.assertEqual(omail.signers[0]["signer"], dirg_hp.UID())

        # Test no match (different absent_signer) -> original signer kept
        omail.signers = None
        api.portal.set_registry_record(rk_rules, [base_rule])
        api.portal.set_registry_record(
            rk_subs,
            [
                {
                    "absent_signer": dirg_hp.UID(),
                    "substitute_signer": dirg_hp.UID(),
                    "valid_from": None,
                    "valid_until": None,
                }
            ],
        )
        modified(omail)
        self.assertEqual(
            omail.signers, [{"signer": bourgmestre_hp.UID(), "approvings": [u"_empty_"], "number": 1, "editor": False}]
        )

        # Test substitute expired (valid_until in past) -> original signer
        omail.signers = None
        api.portal.set_registry_record(rk_rules, [base_rule])
        api.portal.set_registry_record(
            rk_subs,
            [
                {
                    "absent_signer": bourgmestre_hp.UID(),
                    "substitute_signer": dirg_hp.UID(),
                    "valid_from": u"2000/01/01",
                    "valid_until": u"2001/01/01",
                }
            ],
        )
        modified(omail)
        self.assertEqual(
            omail.signers, [{"signer": bourgmestre_hp.UID(), "approvings": [u"_empty_"], "number": 1, "editor": False}]
        )

        # Test substitute not yet active (valid_from in future) -> original signer
        omail.signers = None
        api.portal.set_registry_record(rk_rules, [base_rule])
        api.portal.set_registry_record(
            rk_subs,
            [
                {
                    "absent_signer": bourgmestre_hp.UID(),
                    "substitute_signer": dirg_hp.UID(),
                    "valid_from": u"2099/01/01",
                    "valid_until": None,
                }
            ],
        )
        modified(omail)
        self.assertEqual(
            omail.signers, [{"signer": bourgmestre_hp.UID(), "approvings": [u"_empty_"], "number": 1, "editor": False}]
        )

        # Test substitute within valid date range -> substitute used
        omail.signers = None
        api.portal.set_registry_record(rk_rules, [base_rule])
        api.portal.set_registry_record(
            rk_subs,
            [
                {
                    "absent_signer": bourgmestre_hp.UID(),
                    "substitute_signer": dirg_hp.UID(),
                    "valid_from": u"2000/01/01",
                    "valid_until": u"2100/01/01",
                }
            ],
        )
        modified(omail)
        self.assertEqual(
            omail.signers, [{"signer": dirg_hp.UID(), "approvings": [u"_empty_"], "number": 1, "editor": False}]
        )

    def test_dmsoutgoingmail_modified_approval_annot(self):
        dirg = self.pf["dirg"]
        dirg_hp = dirg["directeur-general"]
        bourg = self.pf["bourgmestre"]
        bourg_hp = bourg["bourgmestre"]
        omail = sub_create(
            self.portal["outgoing-mail"],
            "dmsoutgoingmail",
            datetime.now(),
            "my-id",
            title="My title",
            description="Description",
            send_modes=["post"],
            treating_groups=self.pgof["direction-generale"].UID(),
            mail_type="courrier",
        )
        self.assertEqual(
            omail.signers,
            [
                {"signer": dirg_hp.UID(), "approvings": [u"_empty_"], "number": 1, "editor": True},
                {"signer": bourg_hp.UID(), "approvings": [u"_empty_"], "number": 2, "editor": False},
            ],
        )
        self.assertFalse(omail.esign)
        annot = OMApprovalAdapter(omail).annot
        # after creation, default rules are applied
        self.assertEqual(
            annot,
            {
                "files": [],
                "current_nb": None,
                "approvers": [[], []],
                "session_ids": [],
                "pdf_files": [],
                "approval": [[], []],
                "editors": [True, False],
                "signers": [
                    ("dirg", u"Maxime DG", u"Directeur G\xe9n\xe9ral"),
                    ("bourgmestre", u"Paul BM", u"Bourgmestre"),
                ],
            },
        )
        # we remove a signer
        omail.signers = [{"signer": bourg_hp.UID(), "approvings": [u"_empty_"], "number": 1, "editor": False}]
        modified(omail, Attributes(ISigningBehavior, "ISigningBehavior.signers"))
        annot = OMApprovalAdapter(omail).annot
        self.assertEqual(annot["signers"], [("bourgmestre", u"Paul BM", u"Bourgmestre")])
        self.assertEqual(annot["approvers"], [[]])
        self.assertEqual(annot["editors"], [False])
        # we remove all signers: the annotation must be resynced, not keep the previous approvers.
        # "template_first" avoids the "rules" mode _empty_ placeholder, so signers really stay empty.
        api.portal.set_registry_record(
            "imio.dms.mail.browser.settings.IImioDmsMailConfig.omail_signers_origin", u"template_first"
        )
        omail.signers = []
        modified(omail, Attributes(ISigningBehavior, "ISigningBehavior.signers"))
        annot = OMApprovalAdapter(omail).annot
        self.assertEqual(annot["signers"], [])
        self.assertEqual(annot["approvers"], [])
        self.assertEqual(annot["editors"], [])

    def _setup_omail_with_esign(self):
        """Helper to create an outgoing mail with esign approval and files."""
        self.change_user("admin")
        self.portal.portal_setup.runImportStepFromProfile(
            "profile-imio.dms.mail:singles", "imiodmsmail-activate-om-signing", run_dependencies=False
        )
        set_esign_registry_file_url("https://downloads.files.com")
        intids = getUtility(IIntIds)
        params = {
            "title": u"Courrier sortant test",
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
                    "approvings": [u"_themself_", self.pf["chef"].UID()],
                    "editor": False,
                },
            ],
            "esign": True,
        }
        omail = sub_create(self.portal["outgoing-mail"], "dmsoutgoingmail", datetime.now(), "om", **params)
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
        """Helper to transition omail through full approval to to_be_signed state."""
        pw = self.portal.portal_workflow
        pw.doActionFor(omail, "propose_to_approve")
        approval.start_approval_process()
        # Both signers must approve both files to reach to_be_signed
        approval.approve_file(files[0], "dirg", transition="propose_to_be_signed")
        approval.approve_file(files[1], "dirg", transition="propose_to_be_signed")
        approval.approve_file(files[1], "bourgmestre", transition="propose_to_be_signed")
        approval.approve_file(files[0], "bourgmestre", transition="propose_to_be_signed")

    def test_sign_approve_before_transition(self):
        """Both entry transitions (propose_to_approve / propose_to_be_signed) raise Invalid while a
        file has an invalid sign/approve combination; other transitions are never blocked; and the
        process proceeds once every file is valid again."""
        omail, files, approval = self._setup_omail_with_esign()
        pw = self.portal.portal_workflow
        # two invalid combinations: eligible-but-not-approved, and approved-but-not-to_sign
        files[0].to_sign, files[0].to_approve = True, False
        files[1].to_sign, files[1].to_approve = False, True
        invalid = omail.approval().invalid_sign_approve_files()
        self.assertIn(files[0], invalid)
        self.assertIn(files[1], invalid)
        with self.assertRaises(Invalid) as cm:
            pw.doActionFor(omail, "propose_to_approve")
        self.assertEqual(api.content.get_state(omail), "created")  # raised before state change
        # the raised message lists every invalid file
        files_listed = cm.exception.args[0].mapping["files"]
        self.assertIn(safe_unicode(files[0].Title()), files_listed)
        self.assertEqual(files_listed.count(u", ") + 1, len(invalid))
        # make every file valid (to_approve must match eligibility) => transition proceeds
        for f in omail.approval().invalid_sign_approve_files():
            f.to_approve = approval.is_file_eligible(f)
        self.assertEqual(omail.approval().invalid_sign_approve_files(), [])
        pw.doActionFor(omail, "propose_to_approve")
        self.assertEqual(api.content.get_state(omail), "to_approve")
        # the guard covers only the two transitions: an invalid combo blocks nothing else
        files[0].to_sign, files[0].to_approve = True, False
        self.assertIn(files[0], omail.approval().invalid_sign_approve_files())
        pw.doActionFor(omail, "back_to_creation")
        self.assertEqual(api.content.get_state(omail), "created")
        # "propose_to_be_signed" must be blocked.
        for f in files:
            approval.remove_file_from_approval(f.UID())
        files[1].to_sign, files[1].to_approve = False, False  # keep files[1] valid
        self.assertFalse(omail.has_approvings())
        self.assertEqual(omail.approval().invalid_sign_approve_files(), [files[0]])
        with self.assertRaises(Invalid):
            pw.doActionFor(omail, "propose_to_be_signed")
        self.assertEqual(api.content.get_state(omail), "created")

    def test_file_added_in_to_approve(self):
        """A file added in to_approve is neither to sign nor to approve, and an invalid file never blocks
        the automatic post-approval transition."""
        omail, files, approval = self._setup_omail_with_esign()
        self.portal.portal_workflow.doActionFor(omail, "propose_to_approve")
        approval.start_approval_process()
        # scanned category: to_sign=True, to_approve=False by default
        ct = self.portal["annexes_types"]["outgoing_dms_files"]["outgoing-scanned-dms-file"]
        new_file = createContentInContainer(
            omail,
            "dmsommainfile",
            id="file_added",
            scan_id="012999900000602",
            file=NamedBlobFile("content", filename=u"added.odt"),
            content_category=calculate_category_id(ct),
        )
        self.assertFalse(new_file.to_sign)
        self.assertFalse(new_file.to_approve)
        self.assertNotIn(new_file.UID(), approval.files_uids)
        # an invalid combination (forced) does not block the post-approval transition
        new_file.to_sign = True
        self.assertIn(new_file, omail.approval().invalid_sign_approve_files())
        approval.approve_file(files[0], "dirg", transition="propose_to_be_signed")
        approval.approve_file(files[1], "dirg", transition="propose_to_be_signed")
        approval.approve_file(files[1], "bourgmestre", transition="propose_to_be_signed")
        approval.approve_file(files[0], "bourgmestre", transition="propose_to_be_signed")
        self.assertEqual(api.content.get_state(omail), "to_be_signed")

    def test_i_annex_removed_pdf_file(self):
        """Test i_annex_removed Case 1: removing a generated PDF removes it from approval."""
        omail, files, approval = self._setup_omail_with_esign()
        self._approve_all_files(omail, files, approval)
        self.assertEqual(api.content.get_state(omail), "to_be_signed")
        # Get the generated PDF for files[1]
        pdf_uid = approval.pdf_files_uids[1][0]
        pdf_obj = uuidToObject(pdf_uid)
        self.assertIsNotNone(pdf_obj)
        # The PDF should have conv_from_uid pointing to the source
        self.assertEqual(pdf_obj.conv_from_uid, files[1].UID())
        session_annot = get_session_annotation()
        self.assertIn(pdf_uid, session_annot["uids"])
        self.assertEqual(session_annot["uids"][pdf_uid], 0)
        self.assertIn(pdf_uid, [dic["uid"] for dic in session_annot["sessions"][0]["files"]])

        # Call the subscriber directly to remove the PDF
        event = ObjectRemovedEvent(pdf_obj, omail, pdf_obj.getId())
        i_annex_removed(pdf_obj, event)
        # PDF is removed from session annotation
        self.assertNotIn(pdf_uid, session_annot["uids"])
        self.assertNotIn(pdf_uid, [dic["uid"] for dic in session_annot["sessions"][0]["files"]])
        # PDF is removed from pdf_files_uids annotation
        self.assertNotIn(pdf_uid, [uid for lst in approval.pdf_files_uids for uid in lst])
        # Source file stays in approval (Case 1 only removes the PDF, not the source)
        self.assertIn(files[0].UID(), approval.files_uids)
        self.assertIn(files[1].UID(), approval.files_uids)

    def test_i_annex_removed_pdf_file_not_in_session(self):
        """Test i_annex_removed Case 3: removing a generated PDF that is no longer in a session
        still removes it from approval."""
        omail, files, approval = self._setup_omail_with_esign()
        self._approve_all_files(omail, files, approval)
        pdf_uid = approval.pdf_files_uids[1][0]
        pdf_obj = uuidToObject(pdf_uid)
        remove_files_from_session([pdf_uid])
        self.assertNotIn(pdf_uid, get_session_annotation()["uids"])
        self.assertIn(pdf_uid, approval.pdf_files_uids[1])

        event = ObjectRemovedEvent(pdf_obj, omail, pdf_obj.getId())
        i_annex_removed(pdf_obj, event)
        self.assertNotIn(pdf_uid, [uid for lst in approval.pdf_files_uids for uid in lst])
        self.assertIn(files[1].UID(), approval.files_uids)

    def test_i_annex_removed_pdf_file_not_draft(self):
        """Test i_annex_removed Case 1: removing a PDF when its esign session is not in draft state
        raises Redirect. The PDF stays in the session (deletion is blocked)."""
        omail, files, approval = self._setup_omail_with_esign()
        self._approve_all_files(omail, files, approval)
        self.assertEqual(api.content.get_state(omail), "to_be_signed")
        pdf_uid = approval.pdf_files_uids[1][0]
        pdf_obj = uuidToObject(pdf_uid)
        self.assertIsNotNone(pdf_obj)

        # Simulate the session having been sent to the signing service (no longer draft)
        session_annot = get_session_annotation()
        session_id = session_annot["uids"][pdf_uid]
        session_annot["sessions"][session_id]["state"] = "sent"

        event = ObjectRemovedEvent(pdf_obj, omail, pdf_obj.getId())
        with self.assertRaises(Redirect):
            i_annex_removed(pdf_obj, event)

        # PDF is still registered in the session (deletion was blocked)
        self.assertIn(pdf_uid, session_annot["uids"])
        self.assertIn(pdf_uid, [uid for lst in approval.pdf_files_uids for uid in lst])

    def test_i_annex_removed_source_file(self):
        """Test i_annex_removed Case 2: removing a source file that has linked PDFs raises Redirect.
        The source file and its PDFs are left untouched (deletion is blocked)."""
        omail, files, approval = self._setup_omail_with_esign()
        self._approve_all_files(omail, files, approval)
        self.assertEqual(api.content.get_state(omail), "to_be_signed")
        # We should have PDF files generated
        self.assertTrue(approval.pdf_files_uids[1])
        pdf_uid_1 = approval.pdf_files_uids[1][0]
        self.assertIsNotNone(uuidToObject(pdf_uid_1))

        # Attempting to delete a source file with linked PDFs must be blocked
        event = ObjectRemovedEvent(files[1], omail, files[1].getId())
        with self.assertRaises(Redirect):
            i_annex_removed(files[1], event)

        # Source file and its PDF remain in approval (deletion was blocked)
        self.assertIn(files[1].UID(), approval.files_uids)
        self.assertIsNotNone(uuidToObject(pdf_uid_1))

    def test_i_annex_removed_source_file_no_pdfs(self):
        """Test i_annex_removed Case 2: source file with no linked PDFs is removed from approval."""
        omail, files, approval = self._setup_omail_with_esign()
        # files[0] has no conv_from_uid (it's a source file, not a generated PDF)
        self.assertIsNone(getattr(files[0], "conv_from_uid", None))
        self.assertIn(files[0].UID(), approval.files_uids)
        initial_files_count = len(approval.files_uids)
        # Directly call the subscriber with a removal event
        event = ObjectRemovedEvent(files[0], omail, files[0].getId())
        i_annex_removed(files[0], event)
        # The file should be removed from approval
        self.assertEqual(len(approval.files_uids), initial_files_count - 1)

    def test_task_transition(self):
        # task = createContentInContainer(self.imail, 'task', id='t1')
        task = get_object(oid="courrier1", ptype="dmsincomingmail")["tache1"]
        # no assigned_user and no TaskServiceValidation
        self.assertIsNone(task.assigned_user)
        api.content.transition(task, transition="do_to_assign")
        self.assertEqual(api.content.get_state(task), "to_do")
        # assigned_user and no TaskServiceValidation
        api.content.transition(task, transition="back_in_created2")
        task.assigned_user = "chef"
        api.content.transition(task, transition="do_to_assign")
        self.assertEqual(api.content.get_state(task), "to_do")
        # no assigned_user but TaskServiceValidation but no user in groups
        api.content.transition(task, transition="back_in_created2")
        task.assigned_user = None
        add_applied_adaptation("imio.dms.mail.wfadaptations.TaskServiceValidation", "task_workflow", False)
        api.content.transition(task, transition="do_to_assign")
        self.assertEqual(api.content.get_state(task), "to_do")
        # no assigned_user but TaskServiceValidation and user in groups
        api.content.transition(task, transition="back_in_created2")
        api.group.create(groupname="{}_n_plus_1".format(task.assigned_group), groups=["chef"])
        api.content.transition(task, transition="do_to_assign")
        self.assertEqual(api.content.get_state(task), "to_assign")

    def test_dmsmainfile_modified(self):
        pc = self.portal.portal_catalog
        rid = pc(id="c1")[0].getRID()
        # before mainfile creation
        index_value = pc._catalog.getIndex("SearchableText").getEntryForObject(rid, default=[])
        self.assertListEqual(index_value, ["e0010", "title"])
        # after mainfile creation
        f1 = createContentInContainer(self.imail, "dmsmainfile", id="f1", scan_id="010999900000690")
        index_value = pc._catalog.getIndex("SearchableText").getEntryForObject(rid, default=[])
        self.assertListEqual(index_value, ["e0010", "title", u"010999900000690", "imio010999900000690", u"690"])
        # after mainfile modification
        f1.scan_id = "010999900000691"
        zope.event.notify(ObjectModifiedEvent(f1, Attributes(IScanFields, "IScanFields.scan_id")))
        index_value = pc._catalog.getIndex("SearchableText").getEntryForObject(rid, default=[])
        self.assertListEqual(index_value, ["e0010", "title", u"010999900000691", "imio010999900000691", u"691"])
        # event without scan_id attribute
        zope.event.notify(ObjectModifiedEvent(f1))

    def test_user_related_modification(self):
        voc_inst = AssignedUsersWithDeactivatedVocabulary()
        voc_list = [(t.value, t.title) for t in voc_inst(self.imail)]
        self.assertListEqual(
            voc_list,
            [
                (EMPTY_STRING, _tr(EMPTY_TITLE, "imio.helpers")),
                ("agent", u"Fred Agent"),
                ("encodeur", u"Jean Encodeur"),
                ("lecteur", u"Jef Lecteur"),
                ("dirg", u"Maxime DG"),
                ("chef", u"Michel Chef"),
                ("bourgmestre", u"Paul BM"),
                ("siteadmin", u"siteadmin"),
                ("scanner", u"Scanner"),
                ("agent1", u"Stef Agent"),
                ("imio-support", u"iMio Support (Désactivé)"),
                ("test-user", u"test-user (Désactivé)"),
            ],
        )
        # we change a user property
        member = api.user.get(userid="chef")
        member.setMemberProperties({"fullname": "Michel Chef 2"})
        # we simulate the user form change event
        zope.event.notify(ConfigurationChangedEvent(UserDataConfiglet(self.portal, self.portal.REQUEST), {}))
        voc_list = [(t.value, t.title) for t in voc_inst(self.imail)]
        self.assertListEqual(
            voc_list,
            [
                (EMPTY_STRING, _tr(EMPTY_TITLE, "imio.helpers")),
                ("agent", u"Fred Agent"),
                ("encodeur", u"Jean Encodeur"),
                ("lecteur", u"Jef Lecteur"),
                ("dirg", u"Maxime DG"),
                ("chef", u"Michel Chef 2"),
                ("bourgmestre", u"Paul BM"),
                ("siteadmin", u"siteadmin"),
                ("scanner", u"Scanner"),
                ("agent1", u"Stef Agent"),
                ("imio-support", u"iMio Support (Désactivé)"),
                ("test-user", u"test-user (Désactivé)"),
            ],
        )
        # we change the activated services
        set_registry_organizations(get_registry_organizations()[0:1])  # only keep Direction générale
        api.group.remove_user(groupname="createurs_dossier", username="agent")  # remove agent from global group
        voc_list = [(t.value, t.title) for t in voc_inst(self.imail)]
        self.assertListEqual(
            voc_list,
            [
                (EMPTY_STRING, _tr(EMPTY_TITLE, "imio.helpers")),
                ("encodeur", u"Jean Encodeur"),
                ("dirg", u"Maxime DG"),
                ("chef", u"Michel Chef 2"),
                ("bourgmestre", u"Paul BM"),
                ("siteadmin", u"siteadmin"),
                ("scanner", u"Scanner"),
                ("agent", u"Fred Agent (Désactivé)"),
                ("imio-support", u"iMio Support (Désactivé)"),
                ("lecteur", u"Jef Lecteur (Désactivé)"),
                ("agent1", u"Stef Agent (Désactivé)"),
                ("test-user", u"test-user (Désactivé)"),
            ],
        )
        # wrong configuration change
        zope.event.notify(ConfigurationChangedEvent(self.portal, {}))

    def test_user_deleted(self):
        request = self.portal.REQUEST
        # protected user
        self.assertRaises(Redirect, api.user.delete, username="scanner")
        smi = IStatusMessage(request)
        msgs = smi.show()
        self.assertEqual(msgs[0].message, u"Vous ne pouvez pas effacer l'utilisateur 'scanner'.")
        # having group
        self.assertRaises(Redirect, api.user.delete, "lecteur")
        msgs = smi.show()
        self.assertEqual(msgs[0].message,
                         u"Vous ne pouvez pas effacer l'utilisateur 'lecteur', utilisé dans les groupes.")
        # is used in content
        self.assertRaises(Redirect, api.user.delete, username=TEST_USER_ID)
        msgs = smi.show()
        self.assertEqual(msgs[0].message,
                         u"Vous ne pouvez pas effacer l'utilisateur 'test_user_1_', utilisé dans l'index 'Auteur'.")
        # is used as person user_id
        api.user.create("test@test.be", "testuser", "Password#1")
        agent = self.portal.contacts["personnel-folder"]["agent"]
        agent.userid = "testuser"
        agent.reindexObject()
        self.assertRaises(Redirect, api.user.delete, username="testuser")
        msgs = smi.show()
        self.assertEqual(msgs[0].message,
                         u"Vous ne pouvez pas effacer l'utilisateur 'testuser', utilisé dans l'index 'userid'.")

    def test_group_deleted(self):
        request = self.portal.REQUEST
        # protected group
        self.assertRaises(Redirect, api.group.delete, groupname="expedition")
        smi = IStatusMessage(request)
        msgs = smi.show()
        self.assertEqual(msgs[0].message, u"Vous ne pouvez pas effacer le groupe 'expedition'.")
        # is used in content
        group = "%s_editeur" % get_registry_organizations()[0]
        # we remove this organization to escape plonegroup subscriber
        set_registry_organizations(get_registry_organizations()[1:])
        self.assertRaises(Redirect, api.group.delete, groupname=group)
        msgs = smi.show()
        self.assertEqual(msgs[0].message,
                         u"Vous ne pouvez pas effacer le groupe '%s', utilisé dans l'index 'Groupe assigné'." % group)

    def test_group_assignment(self):
        self.portal.ok = True
        self.portal.acl_users.source_groups.addPrincipalToGroup("agent", "encodeurs")
        self.assertRaises(Redirect, self.portal.acl_users.source_groups.addPrincipalToGroup, "Reviewers", "encodeurs")

    def test_organization_modified(self):
        pc = self.portal.portal_catalog
        self.elec = self.portal["contacts"]["electrabel"]
        rid = pc(id="travaux")[0].getRID()
        index_value = pc._catalog.getIndex("sortable_title").getEntryForObject(rid, default=[])
        self.assertEqual(index_value, "electrabel|travaux 0001|")
        self.elec.title = "Electrabel 1"
        zope.event.notify(ObjectModifiedEvent(self.elec, Attributes(IBasic, "IBasic.title")))
        index_value = pc._catalog.getIndex("sortable_title").getEntryForObject(rid, default=[])
        self.assertEqual(index_value, "electrabel 0001|travaux 0001|")
        rid = pc(id="electrabel")[0].getRID()
        index_value = pc._catalog.getIndex("sortable_title").getEntryForObject(rid, default=[])
        self.assertEqual(index_value, "electrabel 0001|")

    def test_contact_plonegroup_change(self):
        e_groups = [("%s_encodeur" % uid, ("Contributor",)) for uid in get_registry_organizations()]
        e_groups.append(("admin", ("Owner",)))
        e_groups.append(("expedition", ("Contributor",)))
        e_groups.append(("dir_general", ("Contributor",)))
        self.assertSetEqual(set(self.omf.get_local_roles()), set(e_groups))
        self.assertEqual(len(self.omf.get_local_roles()), 15)
        set_registry_organizations(get_registry_organizations()[:3])
        self.assertEqual(len(self.omf.get_local_roles()), 6)
        # TODO tests other changes !!

    def test_cktemplate_moved(self):
        oemf = self.portal["templates"]["oem"]
        srvf = self.portal["contacts"]["plonegroup-organization"]
        org1 = srvf["direction-generale"]
        org2 = srvf["direction-generale"]["secretariat"]
        self.assertIn(org1.UID(), oemf)
        self.assertIn(org2.UID(), oemf)
        mod1 = api.content.create(container=oemf, type="cktemplate", id="mod1", title="Modèle 1")
        annot = IAnnotations(mod1)
        self.assertEqual(annot["dmsmail.cke_tpl_tit"], u"")
        mod1 = api.content.move(mod1, oemf[org1.UID()])
        annot = IAnnotations(mod1)
        self.assertEqual(annot["dmsmail.cke_tpl_tit"], u"Direction générale")
        mod2 = api.content.copy(mod1, oemf[org2.UID()], id="mod2")
        annot = IAnnotations(mod2)
        self.assertEqual(annot["dmsmail.cke_tpl_tit"], u"Direction générale - Secrétariat")
        folder = api.content.create(container=oemf, type="Folder", id="fold1", title="héhéhé")
        mod2 = api.content.move(mod2, folder)
        annot = IAnnotations(mod2)
        self.assertEqual(annot["dmsmail.cke_tpl_tit"], u"héhéhé")
        mod2 = api.content.rename(mod2, "mod-nextgen")
        annot = IAnnotations(mod2)
        self.assertEqual(annot["dmsmail.cke_tpl_tit"], u"héhéhé")

    def _install_esign_registry(self):
        """Install the esign registry records: esign is not activated in this layer."""
        self.portal.portal_setup.runImportStepFromProfile(
            "profile-imio.esign:default", "plone.app.registry", run_dependencies=False
        )

    def _person_usages(self, person):
        """Return the value stored in the 'usages' catalog index for the given person."""
        pc = self.portal.portal_catalog
        rid = pc(UID=person.UID())[0].getRID()
        return pc._catalog.getIndex("usages").getEntryForObject(rid, default=[])

    def test_reindex_person_usages(self):
        # the person's 'usages' index aggregates its held positions' usages
        person = api.content.create(container=self.pf, type="person", id="tester", lastname=u"Tester")
        person.invokeFactory(
            "held_position",
            "hp1",
            position=RelationValue(self.intids.getId(self.pgof["direction-generale"])),
        )
        hp = person["hp1"]
        hp.usages = ["signer", "approving"]
        reindex_person_usages(hp)
        self.assertListEqual(sorted(self._person_usages(person)), ["approving", "signer"])

    def test_held_position_added(self):
        # a fresh person without held positions is not present in the 'usages' index
        person = api.content.create(container=self.pf, type="person", id="tester", lastname=u"Tester")
        self.assertListEqual(self._person_usages(person), [])
        self.assertEqual(len(get_vocab_values(self.portal, "imio.esign.signers")), 2)
        # adding a held position with a usage reindexes the person (held_position_added subscriber)
        person.invokeFactory(
            "held_position",
            "hp1",
            position=RelationValue(self.intids.getId(self.pgof["direction-generale"])),
            usages=["signer"],
        )
        self.assertListEqual(self._person_usages(person), ["signer"])
        # and refreshes the cached signers vocabulary
        self.assertIn(person["hp1"].UID(), get_vocab_values(self.portal, "imio.esign.signers", attr_name="value"))

    def test_held_position_modified(self):
        self._install_esign_registry()
        person = api.content.create(container=self.pf, type="person", id="tester", lastname=u"Tester")
        person.invokeFactory(
            "held_position",
            "hp1",
            position=RelationValue(self.intids.getId(self.pgof["direction-generale"])),
        )
        hp = person["hp1"]
        self.assertListEqual(self._person_usages(person), [])
        # modifying the usages reindexes the person (held_position_modified subscriber)
        hp.usages = ["approving"]
        modified(hp, Attributes(IUsagesBehavior, "IUsagesBehavior.usages"))
        self.assertListEqual(self._person_usages(person), ["approving"])
        # a modification not touching usages leaves the index untouched
        hp.usages = ["signer"]
        modified(hp, Attributes(IBasic, "IBasic.title"))
        self.assertListEqual(self._person_usages(person), ["approving"])
        # dropping the signer usage removes him from the esign signers order
        dirg_hp_uid = self.pf["dirg"]["directeur-general"].UID()
        set_esign_registry_signers_order([hp.UID(), dirg_hp_uid])
        hp.usages = []
        modified(hp, Attributes(IUsagesBehavior, "IUsagesBehavior.usages"))
        self.assertListEqual(get_esign_registry_signers_order(), [dirg_hp_uid])

    def test_held_position_removed(self):
        self._install_esign_registry()
        person = api.content.create(container=self.pf, type="person", id="tester", lastname=u"Tester")
        person.invokeFactory(
            "held_position",
            "hp1",
            position=RelationValue(self.intids.getId(self.pgof["direction-generale"])),
            usages=["signer"],
        )
        self.assertListEqual(self._person_usages(person), ["signer"])
        dirg_hp_uid = self.pf["dirg"]["directeur-general"].UID()
        set_esign_registry_signers_order([person["hp1"].UID(), dirg_hp_uid])
        # removing the held position reindexes the person (held_position_removed subscriber)
        api.content.delete(person["hp1"])
        self.assertListEqual(self._person_usages(person), [])
        # and removes it from the esign signers order
        self.assertListEqual(get_esign_registry_signers_order(), [dirg_hp_uid])

    def test_contact_modified(self):
        hp = self.pf["bourgmestre"]["bourgmestre"]
        self.assertNotIn(u"Renamed", get_vocab(self.portal, "imio.esign.signers").getTerm(hp.UID()).title)
        # renaming a person refreshes the cached signers vocabulary
        hp.get_person().lastname = u"Renamed"
        modified(hp.get_person())
        self.assertIn(u"Renamed", get_vocab(self.portal, "imio.esign.signers").getTerm(hp.UID()).title)

    def test_record_modified(self):
        key = "collective.contact.core.interfaces.IContactCoreParameters.audit_contact_access"
        action = self.portal.portal_actions.user["audit-contacts"]
        template = self.portal.templates["audit-contacts"]
        # audit off at install: the template is not proposed, even to an admin
        self.assertFalse(api.portal.get_registry_record(key))
        self.assertFalse(action.visible)
        self.assertFalse(template.can_be_generated(self.portal))
        # audit on: action shown and template generable
        api.portal.set_registry_record(key, True)
        self.assertTrue(action.visible)
        self.assertTrue(template.enabled)
        self.assertTrue(template.can_be_generated(self.portal))
        # audit off again
        api.portal.set_registry_record(key, False)
        self.assertFalse(action.visible)
        self.assertFalse(template.enabled)

    def test_imiodmsfile_modified(self):
        omail = get_object(oid="reponse1", ptype="dmsoutgoingmail")
        omf = omail["1"]
        sse_vw = omail.restrictedTraverse("server_sent_events")
        # a modification outside Collabora: nothing to wait for
        modified(omf)
        self.assertFalse(hasattr(omf, "generated"))
        # Collabora saves the file through its WOPI callback, asked by "Save & Close"
        request = self.portal.REQUEST
        request.environ["HTTP_X_COOL_WOPI_EXTENDEDDATA"] = "SaveAndClose=true"
        request["PATH_INFO"] = "{}/@@collabora-wopi/files/{}/contents".format(omf.absolute_url_path(), omf.UID())
        request["HTTP_X_COOL_WOPI_ISMODIFIEDBYUSER"] = "true"
        request.method = "POST"
        request._file = BytesIO(omf.file.data)
        wopi_vw = omf.restrictedTraverse("@@collabora-wopi")
        wopi_vw.wopi_mode = "contents"
        wopi_vw()
        self.assertEqual(omf.generated, 3)
        self.assertEqual(omf.edited_by, "siteadmin")
        # the mail view refreshes once documentviewer has rebuilt the preview
        omf.conversion_finished = True
        self.assertIn('"id": "1", "refresh": true', sse_vw())
        self.assertFalse(hasattr(omf, "generated"))
        self.assertFalse(hasattr(omf, "edited_by"))

    def test_imiodmsfile_modified_zopeedit(self):
        omail = get_object(oid="reponse1", ptype="dmsoutgoingmail")
        omf = omail["1"]
        # ZopeEdit saves the file through a WebDAV PUT
        self.portal.REQUEST.environ["REQUEST_METHOD"] = "PUT"
        modified(omf)
        self.assertEqual(omf.generated, 3)
        self.assertEqual(omf.edited_by, "siteadmin")


class TestSignRequestSubscribers(unittest.TestCase, ImioTestHelpers):
    """Integration tests (no mock) for the sign_request event subscribers."""

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        self.change_user("siteadmin")
        self.pf = self.portal["contacts"]["personnel-folder"]

    def test_sign_request_added(self):
        # a titled request computes signers/approvers on add (added -> modified -> update_signers)
        request, _files = create_sign_request(self.portal, oid="sr-add", nb_files=0)
        self.assertEqual(ISignRequestApproval(request).annot["approvers"], [["dirg"], ["bourgmestre"]])

    def test_sign_request_transition(self):
        request, _files = create_sign_request(self.portal, oid="sr-tr", nb_files=1)
        self.assertIsNone(ISignRequestApproval(request).current_nb)
        self.portal.portal_workflow.doActionFor(request, "propose_to_approve")
        self.assertEqual(ISignRequestApproval(request).current_nb, 0)

    def test_sign_request_transition_seal(self):
        request, _files = create_sign_request(self.portal, oid="sr-seal", nb_files=1)
        event = Mock()
        event.transition.id = "propose_to_be_signed"
        # seal with real signers: the session is created after approvals
        request.seal = True
        with patch("imio.dms.mail.subscribers.start_seal_session") as mock_start:
            sign_request_transition(request, event)
            mock_start.assert_not_called()
        # seal only: the files go directly to a seal session
        request.signers = []
        with patch("imio.dms.mail.subscribers.start_seal_session") as mock_start:
            sign_request_transition(request, event)
            mock_start.assert_called_once()

    def test_sign_request_modified(self):
        request, _files = create_sign_request(self.portal, oid="sr-mod", nb_files=0)
        request.signers = [{"number": 1, "signer": self.pf["bourgmestre"]["bourgmestre"].UID(),
                            "approvings": [u"_themself_"], "editor": True}]
        modified(request, Attributes(ISignRequestSigningBehavior, "ISignRequestSigningBehavior.signers"))
        self.assertEqual(ISignRequestApproval(request).annot["approvers"], [["bourgmestre"]])
        # removing all signers resyncs the annotation instead of keeping the previous approvers.
        # Rules are emptied first, otherwise they would recompute signers.
        api.portal.set_registry_record(
            "imio.dms.mail.browser.settings.IImioDmsMailConfig.request_signer_rules", []
        )
        request.signers = []
        modified(request, Attributes(ISignRequestSigningBehavior, "ISignRequestSigningBehavior.signers"))
        annot = ISignRequestApproval(request).annot
        self.assertEqual(annot["signers"], [])
        self.assertEqual(annot["approvers"], [])
        self.assertEqual(annot["editors"], [])

    def test_sign_request_modified_duplicate_email(self):
        request, _files = create_sign_request(self.portal, oid="sr-dup", nb_files=0)
        # two signers resolving to the same person => update_signers raises, surfaced as Invalid
        request.signers = [
            {"number": 1, "signer": self.pf["dirg"]["directeur-general"].UID(),
             "approvings": [u"_themself_"], "editor": True},
            {"number": 2, "signer": self.pf["dirg"]["directeur-general"].UID(),
             "approvings": [u"_themself_"], "editor": False},
        ]
        with self.assertRaises(Invalid):
            modified(request, Attributes(ISignRequestSigningBehavior, "ISignRequestSigningBehavior.signers"))

    def test_signing_before_transition(self):
        """Advancing towards signing is refused while the acroform tags of a signable file are wrong."""
        request, files = create_sign_request(
            self.portal, oid="sr-acroform", nb_files=1, esign=True,
            signers=[{"number": 1, "signer": self.pf["dirg"]["directeur-general"].UID(),
                      "approvings": [u"_themself_"], "editor": True}],
        )
        afile = files[0]
        afile.to_sign = True

        # --- a tag for a signer that does not exist: the transition is refused ---
        afile.file = odt_with_tags(1, 2)
        with self.assertRaises(Invalid) as cm:
            self.portal.portal_workflow.doActionFor(request, "propose_to_approve")
        self.assertEqual(cm.exception.message, u"The transition cannot be done while signature or seal tags are wrong.")
        self.assertEqual(api.content.get_state(request), "created")

        # --- one tag per signer: the transition goes through ---
        afile.file = odt_with_tags(1)
        self.portal.portal_workflow.doActionFor(request, "propose_to_approve")
        self.assertEqual(api.content.get_state(request), "to_approve")

        # --- the automatic transition after the last approval is never refused, sending the session is ---
        afile.file = odt_with_tags(1, 2)
        ISignRequestApproval(request).approve_file(afile, "dirg", transition="propose_to_be_signed")
        self.assertEqual(api.content.get_state(request), "to_be_signed")

        # --- propose_to_be_signed is guarded too: a mail with a seal and no signer never passes ---
        seal_only, sofile = create_om_with_tags(
            self.portal, "om-acroform-seal-only", tag_ids=(u"SCEAU", u"SCEAU"),
            nb_signers=0, esign=False, seal=True,
        )
        with self.assertRaises(Invalid) as cm:
            self.portal.portal_workflow.doActionFor(seal_only, "propose_to_be_signed")
        self.assertEqual(cm.exception.message, u"The transition cannot be done while signature or seal tags are wrong.")
        self.assertEqual(api.content.get_state(seal_only), "created")

        # --- one seal tag: the transition goes through ---
        sofile.file = odt_with_tags(u"SCEAU")
        seal_only.esign = True
        self.portal.portal_workflow.doActionFor(seal_only, "propose_to_be_signed")
        self.assertEqual(api.content.get_state(seal_only), "to_be_signed")

        # --- without esign nor seal, the tags are not checked: the transition goes through ---
        no_esign, _nefile = create_om_with_tags(
            self.portal, "om-acroform-no-esign", tag_ids=(u"SCEAU",), nb_signers=0, esign=False, seal=False,
        )
        self.assertEqual(len(acroform_errors(no_esign)), 1)  # a seal tag but no seal
        self.portal.portal_workflow.doActionFor(no_esign, "propose_to_be_signed")
        self.assertEqual(api.content.get_state(no_esign), "to_be_signed")

    def test_esign_annex_subscribers(self):
        """The imio.esign acroform tags subscribers are replaced by ones for the files of an esign mail only."""
        handlers = [reg.handler for reg in getGlobalSiteManager().registeredHandlers()]
        for name in ("on_annex_added", "on_annex_to_sign_changed", "on_annex_modified"):
            self.assertNotIn(getattr(esign_events, name), handlers)
        status = IStatusMessage(self.portal.REQUEST)

        def messages(afile):
            status.show()  # clears the previous messages
            zope.event.notify(ObjectModifiedEvent(afile))
            return [m.message for m in status.show() if u"Balises acroform" in m.message]

        _omail, afile = create_om_with_tags(self.portal, "om-acroform-subs", tag_ids=(1,))
        self.assertTrue(afile.to_sign)
        self.assertEqual(messages(afile), [u"Balises acroform détectées dans 'Réponse salle.odt' : Signer1"])
        _omail, afile = create_om_with_tags(self.portal, "om-acroform-subs-no-esign", tag_ids=(1,), esign=False)
        self.assertTrue(afile.to_sign)
        self.assertEqual(messages(afile), [])

    def test_i_annex_added(self):
        request, _files = create_sign_request(self.portal, oid="sr-annex", nb_files=0)
        approval = ISignRequestApproval(request)
        self.assertEqual(approval.annot["files"], [])
        ct = self.portal["annexes_types"]["sign_request_appendix_files"]["sign-request-appendix-file"]
        filename = u"3-degradation-voirie.odt"
        with open("%s/batchimport/toprocess/requests/%s" % (PRODUCT_DIR, filename), "rb") as fo:
            afile = createContentInContainer(
                request, "dmsappendixfile", id="f1", scan_id="012999900000601",
                file=NamedBlobFile(fo.read(), filename=filename), content_category=calculate_category_id(ct),
            )
        self.assertIn(afile.UID(), approval.annot["files"])
