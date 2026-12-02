# -*- coding: utf-8 -*-
from collections import OrderedDict
from collective.dexteritytextindexer.indexer import dynamic_searchable_text_indexer
from collective.dms.mailcontent.dmsmail import internalReferenceOutgoingMailDefaultValue
from collective.documentviewer.settings import GlobalSettings
from collective.iconifiedcategory.interfaces import IIconifiedInfos
from collective.iconifiedcategory.utils import calculate_category_id
from collective.iconifiedcategory.utils import get_category_object
from collective.iconifiedcategory.utils import update_categorized_elements
from collective.wfadaptations.api import add_applied_adaptation
from datetime import datetime
from DateTime import DateTime
from imio.dms.mail import PRODUCT_DIR
from imio.dms.mail.adapters import annex_searchable_text
from imio.dms.mail.adapters import default_criterias
from imio.dms.mail.adapters import DmsAppendixFilePrintableAdapter
from imio.dms.mail.adapters import DmsCategorizedObjectInfoAdapter
from imio.dms.mail.adapters import documentviewer_text
from imio.dms.mail.adapters import dv_converts
from imio.dms.mail.adapters import file_md5
from imio.dms.mail.adapters import IdmSearchableExtender
from imio.dms.mail.adapters import im_sender_email_index
from imio.dms.mail.adapters import IncomingMailHighestValidationCriterion
from imio.dms.mail.adapters import IncomingMailInCopyGroupCriterion
from imio.dms.mail.adapters import IncomingMailInTreatingGroupCriterion
from imio.dms.mail.adapters import IncomingMailValidationCriterion
from imio.dms.mail.adapters import ItemSignersAdapter
from imio.dms.mail.adapters import OdmSearchableExtender
from imio.dms.mail.adapters import om_markers
from imio.dms.mail.adapters import OMApprovalAdapter
from imio.dms.mail.adapters import org_sortable_title_index
from imio.dms.mail.adapters import OutgoingMailInCopyGroupCriterion
from imio.dms.mail.adapters import OutgoingMailInTreatingGroupCriterion
from imio.dms.mail.adapters import OutgoingMailValidationCriterion
from imio.dms.mail.adapters import ready_for_email_index
from imio.dms.mail.adapters import ScanSearchableExtender
from imio.dms.mail.adapters import signrequest_approvings_index
from imio.dms.mail.adapters import SignRequestApprovalAdapter
from imio.dms.mail.adapters import SignRequestInCopyGroupCriterion
from imio.dms.mail.adapters import SignRequestInTreatingGroupCriterion
from imio.dms.mail.adapters import state_group_index
from imio.dms.mail.adapters import TaskInAssignedGroupCriterion
from imio.dms.mail.adapters import TaskInProposingGroupCriterion
from imio.dms.mail.adapters import TaskValidationCriterion
from imio.dms.mail.browser.settings import IImioDmsMailConfig
from imio.dms.mail.content.behaviors import ISigningBehavior
from imio.dms.mail.testing import create_sign_request
from imio.dms.mail.testing import DMSMAIL_INTEGRATION_TESTING
from imio.dms.mail.testing import reset_dms_config
from imio.dms.mail.utils import DummyView
from imio.dms.mail.utils import set_dms_config
from imio.dms.mail.utils import sub_create
from imio.esign.adapters import ISignable
from imio.esign.config import set_esign_registry_enforce_signers_order
from imio.esign.config import set_esign_registry_file_url
from imio.esign.config import set_esign_registry_signers_order
from imio.esign.interfaces import IItemOrderProvider
from imio.esign.utils import get_session_annotation
from imio.helpers.content import get_object
from imio.helpers.test_helpers import ImioTestHelpers
from imio.helpers.tests.test_pdf import _pdf_page_count
from plone import api
from plone.dexterity.utils import createContentInContainer
from plone.indexer.interfaces import IIndexer
from plone.namedfile.file import NamedBlobFile
from plone.registry.interfaces import IRegistry
from z3c.relationfield.relation import RelationValue
from zope.annotation import IAnnotations
from zope.component import getAdapter
from zope.component import getMultiAdapter
from zope.component import getUtility
from zope.intid.interfaces import IIntIds
from zope.lifecycleevent import Attributes
from zope.lifecycleevent import ObjectModifiedEvent
from zope.schema.interfaces import IVocabularyFactory

import os
import unittest
import zope.event


class TestAdapters(unittest.TestCase, ImioTestHelpers):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        self.change_user("siteadmin")
        self.pgof = self.portal["contacts"]["plonegroup-organization"]

    def tearDown(self):
        # the modified dmsconfig is kept globally
        reset_dms_config()

    def test_IncomingMailHighestValidationCriterion(self):
        crit = IncomingMailHighestValidationCriterion(self.portal)
        # no groups, => default criterias
        self.assertEqual(crit.query, default_criterias["dmsincomingmail"])
        api.group.create(groupname="111_n_plus_1")
        api.group.add_user(groupname="111_n_plus_1", username="siteadmin")
        self.change_user("siteadmin")
        # update reviewlevels because n_plus_1 level is not applied by default
        set_dms_config(
            ["review_levels", "dmsincomingmail"],
            OrderedDict(
                [
                    ("dir_general", {"st": ["proposed_to_manager"]}),
                    ("_n_plus_1", {"st": ["proposed_to_n_plus_1"], "org": "treating_groups"}),
                ]
            ),
        )
        # in a group _n_plus_1
        self.assertEqual(
            crit.query, {"review_state": {"query": ["proposed_to_n_plus_1"]}, "treating_groups": {"query": ["111"]}}
        )
        api.group.add_user(groupname="dir_general", username="siteadmin")
        self.change_user("siteadmin")
        # in a group dir_general
        self.assertEqual(crit.query, {"review_state": {"query": ["proposed_to_manager"]}})

    def test_IncomingMailValidationCriterion(self):
        crit = IncomingMailValidationCriterion(self.portal)
        # no groups
        self.assertEqual(crit.query, {"state_group": {"query": []}})
        # in a group _n_plus_1
        api.group.create(groupname="111_n_plus_1")
        api.group.add_user(groupname="111_n_plus_1", username="siteadmin")
        self.change_user("siteadmin")
        # update reviewlevels because n_plus_1 level is not applied by default
        set_dms_config(
            ["review_levels", "dmsincomingmail"],
            OrderedDict(
                [
                    ("dir_general", {"st": ["proposed_to_manager"]}),
                    ("_n_plus_1", {"st": ["proposed_to_n_plus_1"], "org": "treating_groups"}),
                ]
            ),
        )
        self.assertEqual(crit.query, {"state_group": {"query": ["proposed_to_n_plus_1,111"]}})
        # in a group dir_general
        api.group.add_user(groupname="dir_general", username="siteadmin")
        self.change_user("siteadmin")
        self.assertEqual(crit.query, {"state_group": {"query": ["proposed_to_manager", "proposed_to_n_plus_1,111"]}})

    def test_OutgoingMailValidationCriterion(self):
        crit = OutgoingMailValidationCriterion(self.portal)
        # no groups
        self.assertEqual(crit.query, {"state_group": {"query": []}})
        # in a group _n_plus_1
        api.group.create(groupname="111_n_plus_1")
        api.group.add_user(groupname="111_n_plus_1", username="siteadmin")
        self.change_user("siteadmin")
        # update reviewlevels because n_plus_1 level is not applied by default
        set_dms_config(
            ["review_levels", "dmsoutgoingmail"],
            OrderedDict([("_n_plus_1", {"st": ["proposed_to_n_plus_1"], "org": "treating_groups"})]),
        )
        self.assertEqual(crit.query, {"state_group": {"query": ["proposed_to_n_plus_1,111"]}})
        # in a group dir_general
        api.group.add_user(groupname="dir_general", username="siteadmin")
        self.change_user("siteadmin")
        self.assertEqual(crit.query, {"state_group": {"query": ["proposed_to_n_plus_1,111"]}})

    def test_TaskValidationCriterion(self):
        crit = TaskValidationCriterion(self.portal)
        # no groups
        self.assertEqual(crit.query, {"state_group": {"query": []}})
        # in a group _n_plus_1
        api.group.create(groupname="111_n_plus_1")
        api.group.add_user(groupname="111_n_plus_1", username="siteadmin")
        self.change_user("siteadmin")
        set_dms_config(
            ["review_levels", "task"],
            OrderedDict([("_n_plus_1", {"st": ["to_assign", "realized"], "org": "assigned_group"})]),
        )
        self.assertEqual(crit.query, {"state_group": {"query": ["to_assign,111", "realized,111"]}})
        # in a group dir_general, but no effect for task criterion
        api.group.add_user(groupname="dir_general", username="siteadmin")
        self.change_user("siteadmin")
        self.assertEqual(crit.query, {"state_group": {"query": ["to_assign,111", "realized,111"]}})

    def test_IncomingMailInTreatingGroupCriterion(self):
        crit = IncomingMailInTreatingGroupCriterion(self.portal)
        self.assertEqual(crit.query, {"treating_groups": {"query": []}})
        api.group.create(groupname="111_n_plus_1")
        api.group.add_user(groupname="111_n_plus_1", username="siteadmin")
        self.change_user("siteadmin")
        self.assertEqual(crit.query, {"treating_groups": {"query": ["111"]}})

    def test_OutgoingMailInTreatingGroupCriterion(self):
        crit = OutgoingMailInTreatingGroupCriterion(self.portal)
        self.assertEqual(crit.query, {"treating_groups": {"query": []}})
        api.group.create(groupname="111_n_plus_1")
        api.group.add_user(groupname="111_n_plus_1", username="siteadmin")
        self.change_user("siteadmin")
        self.assertEqual(crit.query, {"treating_groups": {"query": ["111"]}})

    def test_IncomingMailInCopyGroupCriterion(self):
        crit = IncomingMailInCopyGroupCriterion(self.portal)
        self.assertEqual(crit.query, {"recipient_groups": {"query": []}})
        api.group.create(groupname="111_editeur")
        api.group.add_user(groupname="111_editeur", username="siteadmin")
        self.change_user("siteadmin")
        self.assertEqual(crit.query, {"recipient_groups": {"query": ["111"]}})

    def test_OutgoingMailInCopyGroupCriterion(self):
        crit = OutgoingMailInCopyGroupCriterion(self.portal)
        self.assertEqual(crit.query, {"recipient_groups": {"query": []}})
        api.group.create(groupname="111_editeur")
        api.group.add_user(groupname="111_editeur", username="siteadmin")
        self.change_user("siteadmin")
        self.assertEqual(crit.query, {"recipient_groups": {"query": ["111"]}})

    def test_SignRequestInTreatingGroupCriterion(self):
        crit = SignRequestInTreatingGroupCriterion(self.portal)
        self.assertEqual(crit.query, {"treating_groups": {"query": []}})
        api.group.create(groupname="111_demand_sign")
        api.group.add_user(groupname="111_demand_sign", username="siteadmin")
        self.change_user("siteadmin")
        self.assertEqual(crit.query, {"treating_groups": {"query": ["111"]}})

    def test_SignRequestInCopyGroupCriterion(self):
        crit = SignRequestInCopyGroupCriterion(self.portal)
        self.assertEqual(crit.query, {"recipient_groups": {"query": []}})
        api.group.create(groupname="111_editeur")
        api.group.add_user(groupname="111_editeur", username="siteadmin")
        self.change_user("siteadmin")
        self.assertEqual(crit.query, {"recipient_groups": {"query": ["111"]}})

    def test_approval_property(self):
        om = sub_create(self.portal["outgoing-mail"], "dmsoutgoingmail", datetime.now(), "om-disp")
        self.assertIsInstance(om.approval(), OMApprovalAdapter)
        request, files = create_sign_request(self.portal, oid="sr-disp", signers=[], nb_files=0)
        self.assertIsInstance(request.approval(), SignRequestApprovalAdapter)

    def test_signrequest_approvings_index(self):
        request, files = create_sign_request(self.portal, oid="sr-idx", nb_files=1)
        self.assertEqual(signrequest_approvings_index(request)(), [])
        self.portal.portal_workflow.doActionFor(request, "propose_to_approve")
        self.assertEqual(signrequest_approvings_index(request)(), ["dirg"])

    def test_TaskInAssignedGroupCriterion(self):
        crit = TaskInAssignedGroupCriterion(self.portal)
        self.assertEqual(crit.query, {"assigned_group": {"query": []}})
        api.group.create(groupname="111_editeur")
        api.group.add_user(groupname="111_editeur", username="siteadmin")
        self.change_user("siteadmin")
        self.assertEqual(crit.query, {"assigned_group": {"query": ["111"]}})

    def test_TaskInProposingGroupCriterion(self):
        crit = TaskInProposingGroupCriterion(self.portal)
        self.assertEqual(crit.query, {"mail_type": {"query": []}})
        api.group.create(groupname="111_editeur")
        api.group.add_user(groupname="111_editeur", username="siteadmin")
        self.change_user("siteadmin")
        self.assertEqual(crit.query, {"mail_type": {"query": ["111"]}})

    def test_im_sender_email_index(self):
        dguid = self.pgof["direction-generale"].UID()
        imail = sub_create(
            self.portal["incoming-mail"],
            "dmsincomingmail",
            datetime.now(),
            "id1",
            **{
                "title": u"test",
                "treating_groups": dguid,
                "assigned_user": u"chef",
                "orig_sender_email": u'"Dexter Morgan" <dexter.morgan@mpd.am>',
            }
        )
        indexer = im_sender_email_index(imail)
        self.assertEqual(indexer(), u"dexter.morgan@mpd.am")

    def test_om_markers(self):
        omail = sub_create(
            self.portal["outgoing-mail"], "dmsoutgoingmail", datetime.now(), "my-id", title="My title",
            send_modes=["post"]
        )
        self.assertEqual(om_markers(omail), [])
        omail.email_status = u"sent"
        omail.add_print_status()
        self.assertEqual(om_markers(omail), ["emailSent", "printed"])
        self.assertIn("printed", self.portal.portal_catalog(UID=omail.UID())[0].markers)

    def test_ready_for_email_index(self):
        omail = sub_create(
            self.portal["outgoing-mail"],
            "dmsoutgoingmail",
            datetime.now(),
            "my-id",
            title="My title",
            description="Description",
            send_modes=["post"],
        )
        indexer = ready_for_email_index(omail)
        # not an email
        self.assertFalse(indexer())
        # email without docs
        omail.send_modes = ["email"]
        self.assertTrue(indexer())
        # email with a doc not signed
        filename = u"Réponse salle.odt"
        with open("%s/batchimport/toprocess/outgoing-mail/%s" % (PRODUCT_DIR, filename), "rb") as fo:
            createContentInContainer(omail, "dmsommainfile", file=NamedBlobFile(fo.read(), filename=filename))
        self.assertFalse(indexer())
        # email with another doc signed
        filename = u"Réponse salle.odt"
        with open("%s/batchimport/toprocess/outgoing-mail/%s" % (PRODUCT_DIR, filename), "rb") as fo:
            createContentInContainer(omail, "dmsommainfile", file=NamedBlobFile(fo.read(), filename=filename),
                                     signed=True)
        self.assertTrue(indexer())

    def test_state_group_index(self):
        dguid = self.pgof["direction-generale"].UID()
        imail = sub_create(
            self.portal["incoming-mail"],
            "dmsincomingmail",
            datetime.now(),
            "id1",
            **{"title": u"test", "treating_groups": dguid, "assigned_user": u"chef"}
        )
        indexer = state_group_index(imail)
        self.assertEqual(indexer(), "created")
        api.content.transition(obj=imail, to_state="proposed_to_manager")
        self.assertEqual(indexer(), "proposed_to_manager")
        api.content.transition(obj=imail, to_state="proposed_to_agent")
        self.assertEqual(indexer(), "proposed_to_agent")

        task = createContentInContainer(imail, "task", assigned_group=dguid)
        indexer = state_group_index(task)
        self.assertEqual(indexer(), "created")
        # simulate adaptation
        add_applied_adaptation("imio.dms.mail.wfadaptations.TaskServiceValidation", "task_workflow", False)
        api.group.create(groupname="{}_n_plus_1".format(dguid), groups=["chef"])
        api.content.transition(obj=task, transition="do_to_assign")
        self.assertEqual(indexer(), "to_assign")
        set_dms_config(
            ["review_states", "task"], OrderedDict([("to_assign", {"group": "_n_plus_1", "org": "assigned_group"})])
        )
        self.assertEqual(indexer(), "to_assign,%s" % dguid)

    def test_ScanSearchableExtender(self):
        imail = sub_create(self.portal["incoming-mail"], "dmsincomingmail", datetime.now(), "id1")
        obj = createContentInContainer(imail, "dmsmainfile", id="testid1.pdf", title="title", description="description")
        ext = ScanSearchableExtender(obj)
        self.assertEqual(ext(), "testid1 title description")
        obj = createContentInContainer(imail, "dmsmainfile", id="testid1", title="title.pdf", description="description")
        ext = ScanSearchableExtender(obj)
        self.assertEqual(ext(), "testid1 title description")
        obj = createContentInContainer(
            imail, "dmsmainfile", id="testid2.pdf", title="testid2.PDF", description="description"
        )
        ext = ScanSearchableExtender(obj)
        self.assertEqual(ext(), "testid2 description")
        obj = createContentInContainer(
            imail,
            "dmsmainfile",
            id="010999900000690.pdf",
            title="010999900000690.pdf",
            description="description",
            scan_id="010999900000690",
        )
        ext = ScanSearchableExtender(obj)
        self.assertEqual(ext(), "010999900000690 IMIO010999900000690 description")
        obj = createContentInContainer(
            imail,
            "dmsmainfile",
            id="010999900001691.pdf",
            title="title",
            description="description",
            scan_id="010999900001691",
        )
        ext = ScanSearchableExtender(obj)
        self.assertEqual(ext(), "010999900001691 title IMIO010999900001691 1691 description")
        fh = open("testfile.txt", "w+")
        fh.write("One word\n")
        fh.seek(0)
        file_object = NamedBlobFile(fh.read(), filename=u"testfile.txt")
        obj = createContentInContainer(
            imail,
            "dmsmainfile",
            id="testid2",
            title="title",
            description="description",
            file=file_object,
            scan_id="010999900000690",
        )
        ext = ScanSearchableExtender(obj)
        self.assertEqual(ext(), "testid2 title 010999900000690 IMIO010999900000690 description One word\n")
        # a pdf converted by documentviewer: its extracted text is used
        with open(os.path.join(PRODUCT_DIR, "Extensions", "011500000000001.pdf"), "rb") as fh:
            pdf = fh.read()
        obj = createContentInContainer(
            imail, "dmsmainfile", id="testid3", title="title", file=NamedBlobFile(pdf, filename=u"testid3.pdf")
        )
        ext = ScanSearchableExtender(obj)
        self.assertTrue(ext().startswith("testid3 title Commune de Belleville"))
        # the file is modified and not yet converted: its text is pending
        obj.file = NamedBlobFile(pdf + "\n", filename=u"testid3.pdf")
        self.assertEqual(ext(), "testid3 title")

    def test_file_md5(self):
        self.assertEqual(file_md5(NamedBlobFile("One word\n", filename=u"t.txt")), "e5c5c746835b9526a2e56b11d67e246f")

    def test_dv_converts(self):
        gsettings = GlobalSettings(self.portal)
        omail = get_object(oid="reponse1", ptype="dmsoutgoingmail")
        category = self.portal["annexes_types"]["outgoing_appendix_files"]["outgoing-appendix-file"]
        annex = createContentInContainer(
            omail, "annex", checkConstraints=False, content_category=calculate_category_id(category),
            file=NamedBlobFile("One word\n", filename=u"t.txt")
        )
        # an annex is converted following its category preview
        self.assertEqual(annex.getLayout(), "view")
        self.assertFalse(dv_converts(annex, gsettings))
        category.show_preview = 1
        self.assertTrue(dv_converts(annex, gsettings))
        annex.content_category = u"unknown"
        self.assertFalse(dv_converts(annex, gsettings))
        # a file is converted following its documentviewer layout
        self.assertTrue(dv_converts(omail["1"], gsettings))
        gsettings.auto_convert = False
        self.assertFalse(dv_converts(omail["1"], gsettings))
        gsettings.auto_convert = True

    def test_documentviewer_text(self):
        imail = sub_create(self.portal["incoming-mail"], "dmsincomingmail", datetime.now(), "id1")
        # a txt file is not converted by documentviewer: it must be transformed
        obj = createContentInContainer(imail, "dmsmainfile", file=NamedBlobFile("One word\n", filename=u"t.txt"))
        self.assertIsNone(documentviewer_text(obj, obj.file))
        # documentviewer converts a pdf when added: its extracted text is given
        with open(os.path.join(PRODUCT_DIR, "Extensions", "011500000000001.pdf"), "rb") as fh:
            pdf = fh.read()
        obj = createContentInContainer(imail, "dmsmainfile", file=NamedBlobFile(pdf, filename=u"f.pdf"))
        settings = IAnnotations(obj)["collective.documentviewer"]
        self.assertTrue(settings["successfully_converted"])
        self.assertTrue(documentviewer_text(obj, obj.file).startswith("Commune de Belleville"))
        # previews cleaned by utils.dv_clean: the text blobs are removed, the file must be transformed
        blob_files = settings["blob_files"]
        settings["blob_files"] = {name: blob for name, blob in blob_files.items() if not name.startswith("text/")}
        self.assertIsNone(documentviewer_text(obj, obj.file))
        settings["blob_files"] = blob_files
        # the file is modified and not yet converted: its text is pending
        obj.file = NamedBlobFile(pdf + "\n", filename=u"f.pdf")
        self.assertEqual(documentviewer_text(obj, obj.file), u"")
        # modified more than 2 days ago and still not converted: the conversion is lost, it must be transformed
        obj.setModificationDate(DateTime() - 3)
        self.assertIsNone(documentviewer_text(obj, obj.file))
        obj.setModificationDate(DateTime())
        # the conversion failed: the file must be transformed
        settings["successfully_converted"] = False
        self.assertIsNone(documentviewer_text(obj, obj.file))
        # not yet converted
        del settings["successfully_converted"]
        self.assertEqual(documentviewer_text(obj, obj.file), u"")
        # never converted for more than 2 days (e.g. existing file, lost async job): it must be transformed
        obj.setModificationDate(DateTime() - 3)
        self.assertIsNone(documentviewer_text(obj, obj.file))
        obj.setModificationDate(DateTime())
        # the conversion is blocked
        settings["last_updated"] = "2050-01-01T00:00:00"
        self.assertIsNone(documentviewer_text(obj, obj.file))

    def test_annex_searchable_text(self):
        pc = self.portal.portal_catalog
        omail = get_object(oid="reponse1", ptype="dmsoutgoingmail")
        with open(os.path.join(PRODUCT_DIR, "Extensions", "011500000000001.pdf"), "rb") as fh:
            pdf = fh.read()
        category = self.portal["annexes_types"]["outgoing_appendix_files"]["outgoing-appendix-file"]
        # an annex without preview is not converted: its file is transformed
        annex = createContentInContainer(
            omail, "annex", checkConstraints=False, id="annex1", content_category=calculate_category_id(category),
            file=NamedBlobFile(pdf, filename=u"annex1.pdf")
        )
        self.assertNotIn("successfully_converted", IAnnotations(annex)["collective.documentviewer"])
        self.assertIn("Commune de Belleville", annex_searchable_text(annex)())
        # an annex with preview is converted: the documentviewer text is used
        category.show_preview = 1
        annex = createContentInContainer(
            omail, "annex", checkConstraints=False, id="annex2", content_category=calculate_category_id(category),
            file=NamedBlobFile(pdf, filename=u"annex2.pdf")
        )
        self.assertTrue(IAnnotations(annex)["collective.documentviewer"]["successfully_converted"])
        self.assertIn("Commune de Belleville", annex_searchable_text(annex)())
        # the file is modified and not yet converted: its text is pending
        annex.file = NamedBlobFile(pdf + "\n", filename=u"annex2.pdf")
        self.assertNotIn("Commune de Belleville", annex_searchable_text(annex)())
        # it is the indexer used for dmsappendixfile and annex, not for dmsmainfile
        for obj, indexer_callable in ((annex, annex_searchable_text.callable),
                                      (omail["1"], dynamic_searchable_text_indexer.callable)):
            self.assertIs(getMultiAdapter((obj, pc), IIndexer, name="SearchableText").callable, indexer_callable)

    def test_IdmSearchableExtender(self):
        imail = sub_create(
            self.portal["incoming-mail"],
            "dmsincomingmail",
            datetime.now(),
            "my-id",
            **{"title": u"My title", "description": u"Description"}
        )
        ext = IdmSearchableExtender(imail)
        self.assertEqual(ext(), None)
        createContentInContainer(imail, "dmsmainfile", id="testid1", scan_id="010999900000690")
        self.assertEqual(ext(), u"010999900000690 IMIO010999900000690 690")
        pc = imail.portal_catalog
        rid = pc(id="my-id")[0].getRID()
        index_value = pc._catalog.getIndex("SearchableText").getEntryForObject(rid, default=[])
        self.assertListEqual(
            index_value, ["e0010", "my", "title", "description", u"010999900000690", "imio010999900000690", u"690"]
        )
        createContentInContainer(imail, "dmsmainfile", id="testid2", scan_id="010999900000700")
        self.assertEqual(ext(), u"010999900000690 IMIO010999900000690 690 010999900000700 IMIO010999900000700 700")
        index_value = pc._catalog.getIndex("SearchableText").getEntryForObject(rid, default=[])
        self.assertListEqual(
            index_value,
            [
                "e0010",
                "my",
                "title",
                "description",
                u"010999900000690",
                "imio010999900000690",
                u"690",
                u"010999900000700",
                "imio010999900000700",
                u"700",
            ],
        )

    def test_OdmSearchableExtender(self):
        omail = sub_create(
            self.portal["outgoing-mail"],
            "dmsoutgoingmail",
            datetime.now(),
            "my-id",
            title="My title",
            description="Description",
        )
        ext = OdmSearchableExtender(omail)
        self.assertEqual(ext(), None)
        filename = u"Réponse salle.odt"
        with open("%s/batchimport/toprocess/outgoing-mail/%s" % (PRODUCT_DIR, filename), "rb") as fo:
            createContentInContainer(omail, "dmsommainfile", id="testid1", scan_id="011999900000690",
                                     file=NamedBlobFile(fo.read(), filename=filename))
        self.assertEqual(ext(), u"011999900000690 IMIO011999900000690 690")
        pc = omail.portal_catalog
        rid = pc(id="my-id")[0].getRID()
        index_value = pc._catalog.getIndex("SearchableText").getEntryForObject(rid, default=[])
        self.assertListEqual(
            index_value, ["s0010", "my", "title", "description", u"011999900000690", "imio011999900000690", u"690"]
        )
        filename = u"Réponse salle.odt"
        with open("%s/batchimport/toprocess/outgoing-mail/%s" % (PRODUCT_DIR, filename), "rb") as fo:
            createContentInContainer(omail, "dmsommainfile", id="testid2", scan_id="011999900000700",
                                     file=NamedBlobFile(fo.read(), filename=filename))
        self.assertEqual(ext(), u"011999900000690 IMIO011999900000690 690 011999900000700 IMIO011999900000700 700")
        index_value = pc._catalog.getIndex("SearchableText").getEntryForObject(rid, default=[])
        self.assertListEqual(
            index_value,
            [
                "s0010",
                "my",
                "title",
                "description",
                u"011999900000690",
                "imio011999900000690",
                u"690",
                u"011999900000700",
                "imio011999900000700",
                u"700",
            ],
        )

    def test_org_sortable_title_index(self):
        elec = self.portal["contacts"]["electrabel"]
        trav = elec["travaux"]
        self.assertEqual(org_sortable_title_index(elec)(), "electrabel|")
        self.assertEqual(org_sortable_title_index(trav)(), "electrabel|travaux 0001|")

    def test_IMMCTV(self):
        imail = sub_create(
            self.portal["incoming-mail"],
            "dmsincomingmail",
            datetime.now(),
            "my-id",
            **{"title": u"My title", "mail_type": u"courrier", "assigned_user": u"agent"}
        )
        view = imail.restrictedTraverse("@@view")
        view.update()
        # the title from the vocabulary is well rendered
        self.assertIn("Courrier", view.widgets["mail_type"].render())
        # We deactivate the courrier mail type, the missing value is managed
        settings = getUtility(IRegistry).forInterface(IImioDmsMailConfig, False)
        mail_types = settings.mail_types
        mail_types[0]["active"] = False
        settings.mail_types = mail_types
        voc_inst = getUtility(IVocabularyFactory, "imio.dms.mail.IMActiveMailTypesVocabulary")
        self.assertNotIn("courrier", [t.value for t in voc_inst(imail)])
        view.updateWidgets()
        self.assertIn("Courrier", view.widgets["mail_type"].render())
        # We remove the courrier mail type, the missing value cannot be managed anymore
        settings.mail_types = settings.mail_types[1:]
        view.updateWidgets()
        self.assertNotIn("Courrier", view.widgets["mail_type"].render())
        self.assertIn("Valeur manquante", view.widgets["mail_type"].render())

    def test_OMMCTV(self):
        omail = sub_create(
            self.portal["outgoing-mail"],
            "dmsoutgoingmail",
            datetime.now(),
            "my-id",
            title="My title",
            mail_type="courrier",
        )
        view = omail.restrictedTraverse("@@view")
        view.update()
        # the title from the vocabulary is well rendered
        self.assertIn("Courrier", view.widgets["mail_type"].render())
        # We deactivate the courrier mail type, the missing value is managed
        settings = getUtility(IRegistry).forInterface(IImioDmsMailConfig, False)
        mail_types = settings.omail_types
        mail_types[0]["active"] = False
        settings.omail_types = mail_types
        voc_inst = getUtility(IVocabularyFactory, "imio.dms.mail.OMActiveMailTypesVocabulary")
        self.assertNotIn("courrier", [t.value for t in voc_inst(omail)])
        view.updateWidgets()
        self.assertIn("Courrier", view.widgets["mail_type"].render())
        # We remove the courrier mail type, the missing value cannot be managed anymore
        settings.omail_types = settings.omail_types[1:]
        view.updateWidgets()
        self.assertNotIn("Courrier", view.widgets["mail_type"].render())
        self.assertIn("Valeur manquante", view.widgets["mail_type"].render())


class TestItemSignersAdapter(unittest.TestCase, ImioTestHelpers):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        self.change_user("siteadmin")
        self.portal.portal_setup.runImportStepFromProfile(
            "profile-imio.esign:default", "plone.app.registry", run_dependencies=False
        )
        self.pf = self.portal["contacts"]["personnel-folder"]

    def test_get_signers_order_userids(self):
        dirg_hp = self.pf["dirg"]["directeur-general"].UID()
        bourg_hp = self.pf["bourgmestre"]["bourgmestre"].UID()
        # the bourgmestre also signs as a college member
        college = self.portal["contacts"]["plonegroup-organization"]["college-communal"]
        self.pf["bourgmestre"].invokeFactory(
            "held_position", "college", position=RelationValue(getUtility(IIntIds).getId(college)), usages=["signer"]
        )
        college_hp = self.pf["bourgmestre"]["college"].UID()
        request, _files = create_sign_request(
            self.portal,
            signers=[
                {"number": 1, "signer": college_hp, "approvings": [u"_themself_"], "editor": True},
                {"number": 2, "signer": dirg_hp, "approvings": [u"_themself_"], "editor": False},
            ],
            nb_files=0,
        )
        adapter = ISignable(request)
        self.assertIsInstance(adapter, ItemSignersAdapter)
        # ranked on the held position signing the request, not on the first one of the person
        set_esign_registry_signers_order([bourg_hp, dirg_hp, college_hp])
        self.assertEqual(adapter.get_signers_order_userids(), ["dirg", "bourgmestre"])
        dirg = ("dirg", "dirg@macommune.be", u"Maxime DG", u"Directeur Général")
        bourg = ("bourgmestre", "bourgmestre@macommune.be", u"Paul BM", u"Membre du Collège")
        self.assertEqual(adapter.sort_signers([bourg, dirg]), [bourg, dirg])  # order not enforced
        set_esign_registry_enforce_signers_order(True)
        self.assertEqual(adapter.sort_signers([bourg, dirg]), [dirg, bourg])
        # a held position removed but still in the order and on the item is ignored
        self.pf["bourgmestre"].manage_delObjects(["college"])
        set_esign_registry_signers_order([college_hp, dirg_hp])
        self.assertEqual(adapter.get_signers_order_userids(), ["dirg"])


class TestOMApprovalAdapter(unittest.TestCase, ImioTestHelpers):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        self.pw = self.portal.portal_workflow
        self.change_user("admin")
        self.portal.portal_setup.runImportStepFromProfile(
            "profile-imio.dms.mail:singles", "imiodmsmail-activate-om-signing", run_dependencies=False
        )
        # the examples step enforces a signers order: start without it
        set_esign_registry_enforce_signers_order(False)
        set_esign_registry_signers_order([])
        set_esign_registry_file_url("https://downloads.files.com")
        # Create outgoing mail with two eSign signers and two files to approve
        intids = getUtility(IIntIds)
        self.pgof = self.portal["contacts"]["plonegroup-organization"]
        self.pf = self.portal["contacts"]["personnel-folder"]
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
        self.omail = sub_create(self.portal["outgoing-mail"], "dmsoutgoingmail", datetime.now(), "om", **params)

        filename = u"Réponse salle.odt"
        ct = self.portal["annexes_types"]["outgoing_dms_files"]["outgoing-dms-file"]
        self.files = []
        for i in range(2):
            with open("%s/batchimport/toprocess/outgoing-mail/%s" % (PRODUCT_DIR, filename), "rb") as fo:
                file_object = NamedBlobFile(fo.read(), filename=filename)
                self.files.append(
                    createContentInContainer(
                        self.omail,
                        "dmsommainfile",
                        id="file%s" % i,
                        scan_id="012999900000601",
                        file=file_object,
                        content_category=calculate_category_id(ct),
                    )
                )

        self.approval = OMApprovalAdapter(self.omail)

    def test_reset(self):
        self.assertEqual(self.approval.annot["current_nb"], self.approval.calculate_current_nb())
        self.assertEqual(
            self.approval.annot,
            {
                "files": [self.files[0].UID(), self.files[1].UID()],
                "current_nb": None,
                "approvers": [["dirg"], ["bourgmestre", "chef"]],
                "session_ids": [],
                "pdf_files": [[], []],
                "approval": [
                    [
                        {"status": "w", "approved_on": None, "approved_by": None},
                        {"status": "w", "approved_on": None, "approved_by": None},
                    ],
                    [
                        {"status": "w", "approved_on": None, "approved_by": None},
                        {"status": "w", "approved_on": None, "approved_by": None},
                    ],
                ],
                "editors": [True, False],
                "signers": [
                    ("dirg", u"Maxime DG", u"Directeur G\xe9n\xe9ral"),
                    ("bourgmestre", u"Paul BM", u"Bourgmestre"),
                ],
            },
        )
        self.approval.reset()
        self.assertEqual(self.approval.annot["current_nb"], self.approval.calculate_current_nb())
        self.assertEqual(
            self.approval.annot,
            {
                "files": [],
                "current_nb": None,
                "approvers": [],
                "session_ids": [],
                "pdf_files": [],
                "approval": [],
                "editors": [],
                "signers": [],
            },
        )

    def test_current_nb(self):
        # None, no approval session started
        self.assertIsNone(self.approval.current_nb)

        # 0, first approver
        self.pw.doActionFor(self.omail, "propose_to_approve")
        self.assertEqual(self.approval.current_nb, 0)
        self.approval.approve_file(self.files[0], "dirg")
        self.assertEqual(self.approval.current_nb, 0)
        self.approval.approve_file(self.files[1], "dirg")

        # 1, second approver
        self.assertEqual(self.approval.current_nb, 1)
        self.approval.approve_file(self.files[0], "bourgmestre")
        self.assertEqual(self.approval.current_nb, 1)
        self.approval.approve_file(self.files[1], "bourgmestre")

        # -1, all approvers have approved
        self.assertEqual(self.approval.current_nb, -1)

    def test_current_approvers(self):
        # Empty, no approval session started
        self.assertEqual(self.approval.current_approvers, [])

        # First approver
        self.pw.doActionFor(self.omail, "propose_to_approve")
        self.assertEqual(self.approval.current_approvers, ["dirg"])
        self.approval.approve_file(self.files[0], "dirg")
        self.assertEqual(self.approval.current_approvers, ["dirg"])
        self.approval.approve_file(self.files[1], "dirg")

        # Second approvers
        self.assertEqual(self.approval.current_approvers, ["bourgmestre", "chef"])
        self.approval.approve_file(self.files[0], "bourgmestre")
        self.assertEqual(self.approval.current_approvers, ["bourgmestre", "chef"])
        self.approval.approve_file(self.files[1], "chef")

        # Empty, Approval process finished
        self.assertEqual(self.approval.current_approvers, [])

    def test_get_approver_nb(self):
        self.assertEqual(self.approval.get_approver_nb("dirg"), 0)
        self.assertEqual(self.approval.get_approver_nb("bourgmestre"), 1)
        self.assertEqual(self.approval.get_approver_nb("chef"), 1)
        self.assertIsNone(self.approval.get_approver_nb("agent"))
        self.assertIsNone(self.approval.get_approver_nb("unknown"))

    def test_is_file_eligible(self):
        """A file is approval-eligible only when to_sign, and it is neither a pdf conversion nor a
        mailing file."""
        f = self.files[0]
        # to_sign + not conversion + not mailing => eligible
        f.to_sign = True
        self.assertTrue(self.approval.is_file_eligible(f))
        # not to_sign => not eligible
        f.to_sign = False
        self.assertFalse(self.approval.is_file_eligible(f))
        # exempt: pdf conversion (has conv_from_uid)
        f.to_sign = True
        f.conv_from_uid = "some-source-uid"
        self.assertFalse(self.approval.is_file_eligible(f))
        del f.conv_from_uid
        # exempt: mailing file
        f.need_mailing = True
        self.assertFalse(self.approval.is_file_eligible(f))
        f.need_mailing = False
        self.assertTrue(self.approval.is_file_eligible(f))

    def test_roles(self):
        # Empty, no approval session started
        self.assertEqual(self.approval.roles, {})

        # First approver
        self.approval.start_approval_process()
        self.assertEqual(self.approval.roles, {})
        self.pw.doActionFor(self.omail, "propose_to_approve")
        self.assertEqual(self.approval.roles, {"dirg": ("Reader", "Reviewer", "Editor")})
        self.approval.approve_file(self.files[0], "dirg")
        self.approval.approve_file(self.files[1], "dirg")

        # Second approvers
        self.assertEqual(
            self.approval.roles, {"bourgmestre": ("Reader", "Reviewer"), "chef": ("Reader", "Reviewer"),
                                  "dirg": ("Reader",)}
        )
        self.approval.approve_file(self.files[0], "bourgmestre")
        self.approval.approve_file(self.files[1], "bourgmestre")

        # Approval process finished
        self.assertEqual(
            self.approval.roles, {"bourgmestre": ("Reader",), "chef": ("Reader",), "dirg": ("Reader",)}
        )

    def test_roles2(self):
        self.omail.signers = [
            {
                "number": 1,
                "signer": self.pf["bourgmestre"]["bourgmestre"].UID(),
                "approvings": [u"_themself_"],
                "editor": True,
            },
            {
                "number": 2,
                "signer": self.pf["dirg"]["directeur-general"].UID(),
                "approvings": [self.pf["chef"].UID()],
                "editor": False,
            },
        ]
        zope.event.notify(ObjectModifiedEvent(self.omail, Attributes(ISigningBehavior, "ISigningBehavior.signers")))

        # Empty, no approval session started
        self.assertEqual(self.approval.roles, {})

        # First approver
        self.approval.start_approval_process()
        self.assertEqual(self.approval.roles, {})
        self.pw.doActionFor(self.omail, "propose_to_approve")
        self.assertEqual(self.approval.roles, {"bourgmestre": ("Reader", "Reviewer", "Editor")})
        self.approval.approve_file(self.files[0], "bourgmestre")
        self.approval.approve_file(self.files[1], "bourgmestre")

        # Second approvers and signer
        self.assertEqual(
            self.approval.roles, {"bourgmestre": ("Reader",), "chef": ("Reader", "Reviewer"),
                                  "dirg": ("Reader", "Reviewer")}
        )
        self.approval.approve_file(self.files[0], "chef")
        self.approval.approve_file(self.files[1], "chef")

        # Approval process finished
        self.assertEqual(
            self.approval.roles, {"bourgmestre": ("Reader",), "chef": ("Reader",), "dirg": ("Reader",)}
        )

    def test_start_approval_process(self):
        # Initial state
        self.assertEqual(
            self.approval.annot["approval"],
            [
                [
                    {"status": "w", "approved_on": None, "approved_by": None},
                    {"status": "w", "approved_on": None, "approved_by": None},
                ],
                [
                    {"status": "w", "approved_on": None, "approved_by": None},
                    {"status": "w", "approved_on": None, "approved_by": None},
                ],
            ],
        )
        self.approval.start_approval_process()
        self.assertEqual(
            self.approval.annot["approval"],
            [
                [
                    {"status": "p", "approved_on": None, "approved_by": None},
                    {"status": "p", "approved_on": None, "approved_by": None},
                ],
                [
                    {"status": "w", "approved_on": None, "approved_by": None},
                    {"status": "w", "approved_on": None, "approved_by": None},
                ],
            ],
        )

        # One file was already approved
        now = datetime.now()
        self.approval.annot["approval"] = [
            [
                {"status": "a", "approved_on": now, "approved_by": "dirg"},
                {"status": "w", "approved_on": None, "approved_by": None},
            ],
            [
                {"status": "w", "approved_on": None, "approved_by": None},
                {"status": "w", "approved_on": None, "approved_by": None},
            ],
        ]
        self.approval.start_approval_process()
        self.assertEqual(
            self.approval.annot["approval"],
            [
                [
                    {"status": "a", "approved_on": now, "approved_by": "dirg"},
                    {"status": "p", "approved_on": None, "approved_by": None},
                ],
                [
                    {"status": "w", "approved_on": None, "approved_by": None},
                    {"status": "w", "approved_on": None, "approved_by": None},
                ],
            ],
        )

        # First approver had already approved all files
        self.approval.annot["approval"] = [
            [
                {"status": "a", "approved_on": now, "approved_by": "dirg"},
                {"status": "a", "approved_on": now, "approved_by": "dirg"},
            ],
            [
                {"status": "w", "approved_on": None, "approved_by": None},
                {"status": "w", "approved_on": None, "approved_by": None},
            ],
        ]
        self.approval.start_approval_process()
        self.assertEqual(
            self.approval.annot["approval"],
            [
                [
                    {"status": "a", "approved_on": now, "approved_by": "dirg"},
                    {"status": "a", "approved_on": now, "approved_by": "dirg"},
                ],
                [
                    {"status": "p", "approved_on": None, "approved_by": None},
                    {"status": "p", "approved_on": None, "approved_by": None},
                ],
            ],
        )

        # A file was edited after approval
        self.approval.annot["approval"] = [
            [
                {"status": "a", "approved_on": now, "approved_by": "dirg"},
                {"status": "a", "approved_on": datetime(1900, 1, 1), "approved_by": "dirg"},
            ],
            [
                {"status": "w", "approved_on": None, "approved_by": None},
                {"status": "w", "approved_on": None, "approved_by": None},
            ],
        ]
        self.approval.start_approval_process()
        self.assertEqual(
            self.approval.annot["approval"],
            [
                [
                    {"status": "a", "approved_on": now, "approved_by": "dirg"},
                    {"status": "p", "approved_on": None, "approved_by": None},
                ],
                [
                    {"status": "w", "approved_on": None, "approved_by": None},
                    {"status": "w", "approved_on": None, "approved_by": None},
                ],
            ],
        )

        # One file for second approvers is pending but it should not
        self.approval.annot["approval"] = [
            [
                {"status": "a", "approved_on": now, "approved_by": "dirg"},
                {"status": "w", "approved_on": None, "approved_by": None},
            ],
            [
                {"status": "p", "approved_on": None, "approved_by": None},
                {"status": "w", "approved_on": None, "approved_by": None},
            ],
        ]
        self.approval.start_approval_process()
        self.assertEqual(
            self.approval.annot["approval"],
            [
                [
                    {"status": "a", "approved_on": now, "approved_by": "dirg"},
                    {"status": "p", "approved_on": None, "approved_by": None},
                ],
                [
                    {"status": "w", "approved_on": None, "approved_by": None},
                    {"status": "w", "approved_on": None, "approved_by": None},
                ],
            ],
        )

    def test_update_signers(self):
        self.approval.update_signers()
        # The annotation was reset and rebuilt by the method, Nothing changes
        self.assertEqual(self.approval.annot["current_nb"], self.approval.calculate_current_nb())
        self.assertEqual(
            self.approval.annot,
            {
                "files": [self.files[0].UID(), self.files[1].UID()],
                "current_nb": None,
                "approvers": [["dirg"], ["bourgmestre", "chef"]],
                "session_ids": [],
                "pdf_files": [[], []],
                "approval": [
                    [
                        {"status": "w", "approved_on": None, "approved_by": None},
                        {"status": "w", "approved_on": None, "approved_by": None},
                    ],
                    [
                        {"status": "w", "approved_on": None, "approved_by": None},
                        {"status": "w", "approved_on": None, "approved_by": None},
                    ],
                ],
                "editors": [True, False],
                "signers": [
                    ("dirg", u"Maxime DG", u"Directeur G\xe9n\xe9ral"),
                    ("bourgmestre", u"Paul BM", u"Bourgmestre"),
                ],
            },
        )

        # Approval has started, signers are reset but approvals are left unchanged
        self.pw.doActionFor(self.omail, "propose_to_approve")
        self.approval.approve_file(self.files[0], "dirg")
        approval_datetime = self.approval.annot["approval"][0][0]["approved_on"]
        self.assertEqual(self.approval.annot["current_nb"], self.approval.calculate_current_nb())
        self.assertEqual(
            self.approval.annot,
            {
                "files": [self.files[0].UID(), self.files[1].UID()],
                "current_nb": 0,
                "approvers": [["dirg"], ["bourgmestre", "chef"]],
                "session_ids": [],
                "pdf_files": [[], []],
                "approval": [
                    [
                        {
                            "status": "a",
                            "approved_on": approval_datetime,
                            "approved_by": "dirg",
                        },
                        {"status": "p", "approved_on": None, "approved_by": None},
                    ],
                    [
                        {"status": "w", "approved_on": None, "approved_by": None},
                        {"status": "w", "approved_on": None, "approved_by": None},
                    ],
                ],
                "editors": [True, False],
                "signers": [
                    ("dirg", u"Maxime DG", u"Directeur G\xe9n\xe9ral"),
                    ("bourgmestre", u"Paul BM", u"Bourgmestre"),
                ],
            },
        )
        self.approval.update_signers()
        self.assertEqual(self.approval.annot["current_nb"], self.approval.calculate_current_nb())
        self.assertEqual(
            self.approval.annot,
            {
                "files": [self.files[0].UID(), self.files[1].UID()],
                "current_nb": 0,
                "approvers": [["dirg"], ["bourgmestre", "chef"]],
                "session_ids": [],
                "pdf_files": [[], []],
                "approval": [
                    [
                        {
                            "status": "a",
                            "approved_on": approval_datetime,
                            "approved_by": "dirg",
                        },
                        {"status": "p", "approved_on": None, "approved_by": None},
                    ],
                    [
                        {"status": "w", "approved_on": None, "approved_by": None},
                        {"status": "w", "approved_on": None, "approved_by": None},
                    ],
                ],
                "editors": [True, False],
                "signers": [
                    ("dirg", u"Maxime DG", u"Directeur G\xe9n\xe9ral"),
                    ("bourgmestre", u"Paul BM", u"Bourgmestre"),
                ],
            },
        )

        # A signer does not exist
        self.omail.signers[0]["signer"] = "wrong-uid"
        self.approval.reset()
        self.assertRaises(ValueError, self.approval.update_signers)
        self.omail.signers[0]["signer"] = self.pf["dirg"]["directeur-general"].UID()

        # Duplicate approvers
        self.omail.signers[0]["approvings"].append(self.pf["chef"].UID())
        self.approval.reset()
        self.assertRaises(ValueError, self.approval.update_signers)
        self.omail.signers[0]["approvings"] = [u"_themself_"]

        # Duplicate emails for approvers
        api.user.get("bourgmestre").setMemberProperties({"email": "duplicate@belleville.eb"})
        api.user.get("dirg").setMemberProperties({"email": "duplicate@belleville.eb"})
        self.approval.reset()
        self.assertRaises(ValueError, self.approval.update_signers)

    def test_add_remove_file_to_approval(self):
        self.approval.remove_file_from_approval(self.files[0].UID())
        self.assertEqual(self.approval.annot["current_nb"], self.approval.calculate_current_nb())
        self.assertEqual(
            self.approval.annot,
            {
                "files": [self.files[1].UID()],
                "current_nb": None,
                "approvers": [["dirg"], ["bourgmestre", "chef"]],
                "session_ids": [],
                "pdf_files": [[]],
                "approval": [
                    [{"status": "w", "approved_on": None, "approved_by": None}],
                    [{"status": "w", "approved_on": None, "approved_by": None}],
                ],
                "editors": [True, False],
                "signers": [
                    ("dirg", u"Maxime DG", u"Directeur G\xe9n\xe9ral"),
                    ("bourgmestre", u"Paul BM", u"Bourgmestre"),
                ],
            },
        )

        # File is already removed, nothing changes
        self.approval.remove_file_from_approval(self.files[0].UID())
        self.assertEqual(self.approval.annot["current_nb"], self.approval.calculate_current_nb())
        self.assertEqual(
            self.approval.annot,
            {
                "files": [self.files[1].UID()],
                "current_nb": None,
                "approvers": [["dirg"], ["bourgmestre", "chef"]],
                "session_ids": [],
                "pdf_files": [[]],
                "approval": [
                    [{"status": "w", "approved_on": None, "approved_by": None}],
                    [{"status": "w", "approved_on": None, "approved_by": None}],
                ],
                "editors": [True, False],
                "signers": [
                    ("dirg", u"Maxime DG", u"Directeur G\xe9n\xe9ral"),
                    ("bourgmestre", u"Paul BM", u"Bourgmestre"),
                ],
            },
        )

        # Add a new file
        self.approval.add_file_to_approval(self.files[0].UID())
        self.assertEqual(self.approval.annot["current_nb"], self.approval.calculate_current_nb())
        self.assertEqual(
            self.approval.annot,
            {
                "files": [self.files[1].UID(), self.files[0].UID()],
                "current_nb": None,
                "approvers": [["dirg"], ["bourgmestre", "chef"]],
                "session_ids": [],
                "pdf_files": [[], []],
                "approval": [
                    [
                        {"status": "w", "approved_on": None, "approved_by": None},
                        {"status": "w", "approved_on": None, "approved_by": None},
                    ],
                    [
                        {"status": "w", "approved_on": None, "approved_by": None},
                        {"status": "w", "approved_on": None, "approved_by": None},
                    ],
                ],
                "editors": [True, False],
                "signers": [
                    ("dirg", u"Maxime DG", u"Directeur G\xe9n\xe9ral"),
                    ("bourgmestre", u"Paul BM", u"Bourgmestre"),
                ],
            },
        )

        # File is already added, nothing changes
        self.approval.add_file_to_approval(self.files[0].UID())
        self.assertEqual(self.approval.annot["current_nb"], self.approval.calculate_current_nb())
        self.assertEqual(
            self.approval.annot,
            {
                "files": [self.files[1].UID(), self.files[0].UID()],
                "current_nb": None,
                "approvers": [["dirg"], ["bourgmestre", "chef"]],
                "session_ids": [],
                "pdf_files": [[], []],
                "approval": [
                    [
                        {"status": "w", "approved_on": None, "approved_by": None},
                        {"status": "w", "approved_on": None, "approved_by": None},
                    ],
                    [
                        {"status": "w", "approved_on": None, "approved_by": None},
                        {"status": "w", "approved_on": None, "approved_by": None},
                    ],
                ],
                "editors": [True, False],
                "signers": [
                    ("dirg", u"Maxime DG", u"Directeur G\xe9n\xe9ral"),
                    ("bourgmestre", u"Paul BM", u"Bourgmestre"),
                ],
            },
        )

    def test_is_file_approved(self):
        # Test unknown file
        self.assertFalse(self.approval.is_file_approved("unknown-file-uid", "dirg"))

        # Test partially approved file
        self.pw.doActionFor(self.omail, "propose_to_approve")
        self.approval.approve_file(self.files[0], "dirg")
        self.assertTrue(self.approval.is_file_approved(self.files[0].UID(), totally=False))
        self.assertFalse(self.approval.is_file_approved(self.files[0].UID(), totally=True))

        # Test fully approved file
        self.approval.approve_file(self.files[1], "dirg")
        self.approval.approve_file(self.files[0], "bourgmestre")
        self.assertTrue(self.approval.is_file_approved(self.files[0].UID(), totally=False))
        self.assertTrue(self.approval.is_file_approved(self.files[0].UID(), totally=True))
        self.assertTrue(self.approval.is_file_approved(self.files[1].UID(), totally=False))
        self.assertFalse(self.approval.is_file_approved(self.files[1].UID(), totally=True))

        # Test nb
        self.assertFalse(self.approval.is_file_approved(self.files[0].UID(), nb=999))
        self.assertTrue(self.approval.is_file_approved(self.files[0].UID(), nb=0))
        self.assertTrue(self.approval.is_file_approved(self.files[0].UID(), nb=1))
        self.assertTrue(self.approval.is_file_approved(self.files[1].UID(), nb=0))
        self.assertFalse(self.approval.is_file_approved(self.files[1].UID(), nb=1))

    def test_can_approve(self):
        # Test too early
        self.assertFalse(self.approval.can_approve("dirg", self.files[0].UID()))
        self.pw.doActionFor(self.omail, "propose_to_approve")
        self.assertTrue(self.approval.can_approve("dirg", self.files[0].UID()))

        # Test cannot approve now
        self.assertFalse(self.approval.can_approve("chef", self.files[0].UID()))
        self.assertFalse(self.approval.can_approve("bourgmestre", self.files[0].UID()))

        # Test user is not an approver
        self.assertFalse(self.approval.can_approve("agent", self.files[0].UID()))

        # Test file is not to be approved
        self.assertFalse(self.approval.can_approve("dirg", "other-file-uid"))

        # Test already approved file
        self.approval.approve_file(self.files[0], "dirg")
        self.assertTrue(self.approval.can_approve("dirg", self.files[0].UID()))

        # Test second approvers
        self.approval.approve_file(self.files[1], "dirg")
        self.assertTrue(self.approval.can_approve("bourgmestre", self.files[0].UID()))
        self.assertTrue(self.approval.can_approve("bourgmestre", self.files[1].UID()))

    def test_approve_file(self):
        # Approval not started yet
        self.assertRaises(ValueError, self.approval.approve_file, self.files[0], "dirg")

        # Test file is not to be approved
        self.pw.doActionFor(self.omail, "propose_to_approve")
        self.approval.remove_file_from_approval(self.files[1].UID())
        self.assertRaises(ValueError, self.approval.approve_file, self.files[1], "dirg")

        # dirg approves files
        self.approval.add_file_to_approval(self.files[1].UID())
        self.approval.start_approval_process()
        self.assertEqual(self.approval.annot["current_nb"], self.approval.calculate_current_nb())
        self.assertEqual(
            self.approval.annot,
            {
                "files": [self.files[0].UID(), self.files[1].UID()],
                "current_nb": 0,
                "approvers": [["dirg"], ["bourgmestre", "chef"]],
                "session_ids": [],
                "pdf_files": [[], []],
                "approval": [
                    [
                        {"status": "p", "approved_on": None, "approved_by": None},
                        {"status": "p", "approved_on": None, "approved_by": None},
                    ],
                    [
                        {"status": "w", "approved_on": None, "approved_by": None},
                        {"status": "w", "approved_on": None, "approved_by": None},
                    ],
                ],
                "editors": [True, False],
                "signers": [
                    ("dirg", u"Maxime DG", u"Directeur G\xe9n\xe9ral"),
                    ("bourgmestre", u"Paul BM", u"Bourgmestre"),
                ],
            },
        )
        values = {}
        self.assertEqual(
            self.approval.approve_file(self.files[0], "dirg", values=values, transition="propose_to_be_signed"),
            (True, True),
        )
        self.assertEqual(values, {})
        dirg_approval_datetime_1 = self.approval.annot["approval"][0][0]["approved_on"]
        self.assertEqual(self.approval.annot["current_nb"], self.approval.calculate_current_nb())
        self.assertEqual(
            self.approval.annot,
            {
                "files": [self.files[0].UID(), self.files[1].UID()],
                "current_nb": 0,
                "approvers": [["dirg"], ["bourgmestre", "chef"]],
                "session_ids": [],
                "pdf_files": [[], []],
                "approval": [
                    [
                        {"status": "a", "approved_on": dirg_approval_datetime_1, "approved_by": "dirg"},
                        {"status": "p", "approved_on": None, "approved_by": None},
                    ],
                    [
                        {"status": "w", "approved_on": None, "approved_by": None},
                        {"status": "w", "approved_on": None, "approved_by": None},
                    ],
                ],
                "editors": [True, False],
                "signers": [
                    ("dirg", u"Maxime DG", u"Directeur G\xe9n\xe9ral"),
                    ("bourgmestre", u"Paul BM", u"Bourgmestre"),
                ],
            },
        )

        # Test admin somehow approving a file one step ahead (test c_a)
        self.assertEqual(
            self.approval.approve_file(self.files[1], "admin", values=values, transition="propose_to_be_signed", c_a=1),
            (True, True),
        )
        bourgmestre_approval_datetime_2 = self.approval.annot["approval"][1][1]["approved_on"]
        self.assertEqual(self.approval.annot["current_nb"], self.approval.calculate_current_nb())
        self.assertEqual(
            self.approval.annot,
            {
                "files": [self.files[0].UID(), self.files[1].UID()],
                "current_nb": 0,
                "approvers": [["dirg"], ["bourgmestre", "chef"]],
                "session_ids": [],
                "pdf_files": [[], []],
                "approval": [
                    [
                        {"status": "a", "approved_on": dirg_approval_datetime_1, "approved_by": "dirg"},
                        {"status": "p", "approved_on": None, "approved_by": None},
                    ],
                    [
                        {"status": "w", "approved_on": None, "approved_by": None},
                        {"status": "a", "approved_on": bourgmestre_approval_datetime_2, "approved_by": "admin"},
                    ],
                ],
                "editors": [True, False],
                "signers": [
                    ("dirg", u"Maxime DG", u"Directeur G\xe9n\xe9ral"),
                    ("bourgmestre", u"Paul BM", u"Bourgmestre"),
                ],
            },
        )

        self.assertEqual(
            self.approval.approve_file(self.files[1], "dirg", values=values, transition="propose_to_be_signed"),
            (True, True),
        )
        self.assertEqual(values, {"approved": True})
        dirg_approval_datetime_2 = self.approval.annot["approval"][0][1]["approved_on"]
        self.assertEqual(self.approval.annot["current_nb"], self.approval.calculate_current_nb())
        self.assertEqual(
            self.approval.annot,
            {
                "files": [self.files[0].UID(), self.files[1].UID()],
                "current_nb": 1,
                "approvers": [["dirg"], ["bourgmestre", "chef"]],
                "session_ids": [],
                "pdf_files": [[], []],
                "approval": [
                    [
                        {"status": "a", "approved_on": dirg_approval_datetime_1, "approved_by": "dirg"},
                        {"status": "a", "approved_on": dirg_approval_datetime_2, "approved_by": "dirg"},
                    ],
                    [
                        {"status": "p", "approved_on": None, "approved_by": None},
                        {"status": "a", "approved_on": bourgmestre_approval_datetime_2, "approved_by": "admin"},
                    ],
                ],
                "editors": [True, False],
                "signers": [
                    ("dirg", u"Maxime DG", u"Directeur G\xe9n\xe9ral"),
                    ("bourgmestre", u"Paul BM", u"Bourgmestre"),
                ],
            },
        )

        # bourgmestre approves files
        self.assertEqual(api.content.get_state(self.omail), "to_approve")
        values = {}
        self.assertEqual(
            self.approval.approve_file(self.files[0], "bourgmestre", values=values, transition="propose_to_be_signed"),
            (True, True),
        )
        self.assertEqual(values, {"approved": True})
        bourgmestre_approval_datetime_1 = self.approval.annot["approval"][1][0]["approved_on"]
        self.assertEqual(self.approval.annot["current_nb"], self.approval.calculate_current_nb())
        self.assertEqual(
            self.approval.annot,
            {
                "files": [self.files[0].UID(), self.files[1].UID()],
                "current_nb": -1,
                "approvers": [["dirg"], ["bourgmestre", "chef"]],
                "session_ids": [0],
                "pdf_files": [[self.omail["file0"].UID()], [self.omail["file1"].UID()]],
                "approval": [
                    [
                        {"status": "a", "approved_on": dirg_approval_datetime_1, "approved_by": "dirg"},
                        {"status": "a", "approved_on": dirg_approval_datetime_2, "approved_by": "dirg"},
                    ],
                    [
                        {"status": "a", "approved_on": bourgmestre_approval_datetime_1, "approved_by": "bourgmestre"},
                        {"status": "a", "approved_on": bourgmestre_approval_datetime_2, "approved_by": "admin"},
                    ],
                ],
                "editors": [True, False],
                "signers": [
                    ("dirg", u"Maxime DG", u"Directeur G\xe9n\xe9ral"),
                    ("bourgmestre", u"Paul BM", u"Bourgmestre"),
                ],
            },
        )
        self.assertEqual(api.content.get_state(self.omail), "to_be_signed")

    def test_unapprove_file(self):
        self.pw.doActionFor(self.omail, "propose_to_approve")

        # Cannot unapprove file that is not to approved
        self.approval.remove_file_from_approval(self.files[1].UID())
        self.assertRaises(ValueError, self.approval.unapprove_file, self.files[1], "dirg")

        # Cannot unapprove file with wrong signer
        self.assertRaises(ValueError, self.approval.unapprove_file, self.files[0], "agent")
        self.approval.approve_file(self.files[0], "dirg")
        dirg_approval_datetime = self.approval.annot["approval"][0][0]["approved_on"]
        self.approval.approve_file(self.files[0], "bourgmestre")
        bourgmestre_approval_datetime = self.approval.annot["approval"][1][0]["approved_on"]
        self.assertEqual(self.approval.annot["current_nb"], self.approval.calculate_current_nb())
        self.assertEqual(
            self.approval.annot,
            {
                "files": [self.files[0].UID()],
                "current_nb": -1,
                "approvers": [["dirg"], ["bourgmestre", "chef"]],
                "session_ids": [0],
                "pdf_files": [[self.files[0].UID()]],
                "approval": [
                    [
                        {"status": "a", "approved_on": dirg_approval_datetime, "approved_by": "dirg"},
                    ],
                    [
                        {"status": "a", "approved_on": bourgmestre_approval_datetime, "approved_by": "bourgmestre"},
                    ],
                ],
                "editors": [True, False],
                "signers": [
                    ("dirg", u"Maxime DG", u"Directeur G\xe9n\xe9ral"),
                    ("bourgmestre", u"Paul BM", u"Bourgmestre"),
                ],
            },
        )

        # Unapprove first approver
        self.approval.unapprove_file(self.files[0], "dirg")
        self.assertEqual(self.approval.annot["current_nb"], self.approval.calculate_current_nb())
        self.assertEqual(
            self.approval.annot,
            {
                "files": [self.files[0].UID()],
                "current_nb": 0,
                "approvers": [["dirg"], ["bourgmestre", "chef"]],
                "session_ids": [0],
                "pdf_files": [[self.files[0].UID()]],
                "approval": [
                    [{"status": "p", "approved_on": None, "approved_by": None}],
                    [
                        {
                            "status": "a",
                            "approved_on": bourgmestre_approval_datetime,
                            "approved_by": "bourgmestre",
                        }
                    ],
                ],
                "editors": [True, False],
                "signers": [
                    ("dirg", u"Maxime DG", u"Directeur G\xe9n\xe9ral"),
                    ("bourgmestre", u"Paul BM", u"Bourgmestre"),
                ],
            },
        )
        self.assertEqual(self.approval.current_nb, 0)

        # Unapprove second approver
        self.approval.unapprove_file(self.files[0], "bourgmestre")
        self.assertEqual(self.approval.annot["current_nb"], self.approval.calculate_current_nb())
        self.assertEqual(
            self.approval.annot,
            {
                "files": [self.files[0].UID()],
                "current_nb": 0,
                "approvers": [["dirg"], ["bourgmestre", "chef"]],
                "session_ids": [0],
                "pdf_files": [[self.files[0].UID()]],
                "approval": [
                    [{"status": "p", "approved_on": None, "approved_by": None}],
                    [{"status": "w", "approved_on": None, "approved_by": None}],
                ],
                "editors": [True, False],
                "signers": [
                    ("dirg", u"Maxime DG", u"Directeur G\xe9n\xe9ral"),
                    ("bourgmestre", u"Paul BM", u"Bourgmestre"),
                ],
            },
        )
        self.assertEqual(self.approval.current_nb, 0)

    def test_add_mail_files_to_session(self):
        # No files
        self.approval.remove_file_from_approval(self.files[0].UID())
        self.approval.remove_file_from_approval(self.files[1].UID())
        self.assertEqual(self.approval.add_mail_files_to_session(), (False, "No files"))

        # generate from model
        view = self.omail.restrictedTraverse("persistent-document-generation")
        view.pod_template = self.portal["templates"]["om"]["main"]
        view.output_format = "odt"
        doc = view.generate_persistent_doc(view.pod_template, view.output_format)

        # Not all files approved
        self.approval.add_file_to_approval(doc.UID())
        self.pw.doActionFor(self.omail, "propose_to_approve")
        self.assertEqual(self.approval.add_mail_files_to_session(), (False, "Not all files approved"))

        self.approval.annot["approval"][0][0]["status"] = "a"
        self.approval.annot["approval"][1][0]["status"] = "a"

        orig_scanid = doc.scan_id
        # Bad scan_id
        doc.scan_id = "wrong"
        self.assertEqual(
            self.approval.add_mail_files_to_session(),
            (False, "Bad scan_id for file uid ${uid}"),
        )
        doc.scan_id = orig_scanid

        # Good case
        self.assertEqual(len(self.omail.values()), 3)
        self.assertIn(orig_scanid, self.omail)
        self.assertEqual(
            get_session_annotation(),
            {
                "numbering": 0,
                "sessions": {},
                "uids": {},
                "c_uids": {},
            },
        )
        self.assertEqual(self.approval.add_mail_files_to_session(),
                         (True, "${count} file(s) added to session(s) ${session_ids}"))
        self.assertEqual(len(self.omail.values()), 4)
        self.assertIn("modele-de-base-s0010-courrier-sortant-test.pdf", self.omail)
        pdf_file = self.omail["modele-de-base-s0010-courrier-sortant-test.pdf"]
        self.assertEqual(self.approval.annot["pdf_files"], [[pdf_file.UID()]])
        self.assertEqual(pdf_file.title, u"Modele de base S0010 Courrier sortant test.pdf")
        self.assertTrue(pdf_file.to_sign)
        self.assertFalse(pdf_file.to_approve)
        self.assertFalse(pdf_file.approved)
        self.assertEqual(pdf_file.scan_id, orig_scanid)
        self.assertIsNone(pdf_file.scan_user)
        self.assertEqual(pdf_file.content_category, "plone-annexes_types_-_outgoing_dms_files_-_outgoing-dms-file")
        self.assertEqual(pdf_file.conv_from_uid, doc.UID())
        last_update = get_session_annotation()["sessions"][0]["last_update"]
        self.assertEqual(
            get_session_annotation(),
            {
                "sessions": {
                    0: {
                        "files": [
                            {
                                "status": "",
                                "context_uid": self.omail.UID(),
                                "scan_id": orig_scanid,
                                "uid": pdf_file.UID(),
                                "title": u"Modele de base S0010 Courrier sortant test.pdf",
                                "filename": u"Modele de base S0010 Courrier sortant test__{}.pdf".format(
                                    pdf_file.UID()),
                            }
                        ],
                        "discriminators": ("dmsoutgoingmail",),
                        "watchers": [],
                        "title": u'[iA.Docs] Courrier sortant - 012999900000',
                        "state": "draft",
                        "signers": [
                            {
                                "status": "",
                                "position": u"Directeur G\xe9n\xe9ral",
                                "fullname": u"Maxime DG",
                                "userid": "dirg",
                                "email": "dirg@macommune.be",
                            },
                            {
                                "status": "",
                                "position": u"Bourgmestre",
                                "fullname": u"Paul BM",
                                "userid": "bourgmestre",
                                "email": "bourgmestre@macommune.be",
                            },
                        ],
                        "last_update": last_update,
                        "returns": [],
                        "client_id": "0129999",
                        "seal": False,
                        "sign_url": None,
                        "sign_id": "012999900000",
                        "size": pdf_file.file.size,
                        "acroform": True,
                    }
                },
                "numbering": 1,
                "uids": {pdf_file.UID(): 0},
                "c_uids": {self.omail.UID(): [pdf_file.UID()]},
            },
        )
        self.assertEqual(len(self.approval.session_ids), 1)
        self.assertEqual(self.approval.session_ids[0], 0)

        # Already done
        self.assertEqual(self.approval.add_mail_files_to_session(),
                         (True, "${count} file(s) added to session(s) ${session_ids}"))
        last_update = get_session_annotation()["sessions"][0]["last_update"]
        self.assertEqual(
            get_session_annotation(),
            {
                "sessions": {
                    0: {
                        "files": [
                            {
                                "status": "",
                                "context_uid": self.omail.UID(),
                                "scan_id": orig_scanid,
                                "uid": pdf_file.UID(),
                                "title": u"Modele de base S0010 Courrier sortant test.pdf",
                                "filename": u"Modele de base S0010 Courrier sortant test__{}.pdf".format(
                                    pdf_file.UID()),
                            }
                        ],
                        "discriminators": ("dmsoutgoingmail",),
                        "watchers": [],
                        "title": u'[iA.Docs] Courrier sortant - 012999900000',
                        "state": "draft",
                        "signers": [
                            {
                                "status": "",
                                "position": u"Directeur G\xe9n\xe9ral",
                                "fullname": u"Maxime DG",
                                "userid": "dirg",
                                "email": "dirg@macommune.be",
                            },
                            {
                                "status": "",
                                "position": u"Bourgmestre",
                                "fullname": u"Paul BM",
                                "userid": "bourgmestre",
                                "email": "bourgmestre@macommune.be",
                            },
                        ],
                        "last_update": last_update,
                        "returns": [],
                        "client_id": "0129999",
                        "seal": False,
                        "sign_url": None,
                        "sign_id": "012999900000",
                        "size": pdf_file.file.size,
                        "acroform": True,
                    }
                },
                "numbering": 1,
                "uids": {pdf_file.UID(): 0},
                "c_uids": {self.omail.UID(): [pdf_file.UID()]},
            },
        )

    def test_create_pdf_file_from_pdf(self):
        """Through the esignature process, a PDF file gets a QR barcode page appended."""

        # Replace existing ODT files with a PDF file in the approval process
        self.approval.remove_file_from_approval(self.files[0].UID())
        self.approval.remove_file_from_approval(self.files[1].UID())
        ct = self.portal["annexes_types"]["outgoing_dms_files"]["outgoing-dms-file"]
        with open("%s/tests/files/example.pdf" % PRODUCT_DIR, "rb") as fo:
            pdf_data = fo.read()
        pdf_fobj = createContentInContainer(
            self.omail,
            "dmsommainfile",
            id="pdffile",
            scan_id="012999900000601",
            file=NamedBlobFile(pdf_data, filename=u"example.pdf"),
            content_category=calculate_category_id(ct),
        )

        self.pw.doActionFor(self.omail, "propose_to_approve")
        self.approval.approve_file(pdf_fobj, "dirg")
        self.approval.approve_file(pdf_fobj, "bourgmestre")

        # 2 ODT originals + 1 PDF original and merged PDF
        self.assertEqual(len(list(self.omail.objectIds())), 3)

        # Locate the created PDF via the approval annotation
        new_uid = self.approval.annot["pdf_files"][0][0]
        self.assertEqual(new_uid, pdf_fobj.UID())  # PDF original != merged PDF

        pdf_file = pdf_fobj
        # Check page count: 6 pages (example.pdf) + 1 barcode page = 7
        page_count = _pdf_page_count(pdf_file.file.data)
        self.assertEqual(page_count, 7)

        # Check all required attributes
        self.assertTrue(pdf_file.to_sign)
        self.assertFalse(pdf_file.signed)
        self.assertTrue(pdf_file.to_approve)
        self.assertTrue(pdf_file.approved)
        self.assertFalse(pdf_file.to_print)
        self.assertEqual(pdf_file.content_category, "plone-annexes_types_-_outgoing_dms_files_-_outgoing-dms-file")
        self.assertFalse(hasattr(pdf_file, "conv_from_uid"))

    def test_create_pdf_file_from_odt(self):
        """Through the esignature process, a real ODT file is embedded
        with the download code bar template then converted to PDF."""

        # Keep self.files[0] (ODT) in approval; remove file1
        self.approval.remove_file_from_approval(self.files[1].UID())

        self.pw.doActionFor(self.omail, "propose_to_approve")
        self.approval.approve_file(self.files[0], "dirg")
        self.approval.approve_file(self.files[0], "bourgmestre")

        # 2 ODT originals but the first one has been converted
        self.assertEqual(len(list(self.omail.objectIds())), 2)
        self.assertTrue(self.files[0].file.filename.endswith(u".pdf"))
        self.assertTrue(self.files[1].file.filename.endswith(u".odt"))
        pdf_file = self.files[0]

        # Check page count: at least one page produced by the conversion
        page_count = _pdf_page_count(pdf_file.file.data)
        self.assertGreaterEqual(page_count, 1)

        # Check all required attributes
        self.assertTrue(pdf_file.to_sign)
        self.assertFalse(pdf_file.signed)
        self.assertTrue(pdf_file.to_approve)
        self.assertTrue(pdf_file.approved)
        self.assertFalse(pdf_file.to_print)
        self.assertFalse(self.files[1].to_print)
        self.assertEqual(pdf_file.content_category, "plone-annexes_types_-_outgoing_dms_files_-_outgoing-dms-file")
        self.assertFalse(hasattr(pdf_file, "conv_from_uid"))

    def test_create_pdf_file_from_docx(self):
        """Through the esignature process, a DOCX file is converted to PDF
        with a QR barcode page appended."""

        api.portal.set_registry_record(
            "imio.dms.mail.browser.settings.IImioDmsMailConfig.omail_esign_formats",
            ["odt", "pdf", "docx"],
        )

        try:
            # Remove existing ODT files from approval, then add a DOCX file
            self.approval.remove_file_from_approval(self.files[0].UID())
            self.approval.remove_file_from_approval(self.files[1].UID())
            ct = self.portal["annexes_types"]["outgoing_dms_files"]["outgoing-dms-file"]
            with open("%s/batchimport/toprocess/incoming-mail/in-courrier4.docx" % PRODUCT_DIR, "rb") as fo:
                doc_data = fo.read()
            doc_fobj = createContentInContainer(
                self.omail,
                "dmsommainfile",
                id="docfile",
                scan_id="012999900000601",
                file=NamedBlobFile(
                    doc_data,
                    contentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    filename=u"in-courrier4.docx",
                ),
                content_category=calculate_category_id(ct),
            )

            self.pw.doActionFor(self.omail, "propose_to_approve")
            # Signer 0 (dirg) approves — no session creation yet
            self.approval.approve_file(doc_fobj, "dirg")
            # Signer 1 (bourgmestre) approves — triggers add_mail_files_to_session()
            self.approval.approve_file(doc_fobj, "bourgmestre")
        finally:
            api.portal.set_registry_record(
                "imio.dms.mail.browser.settings.IImioDmsMailConfig.omail_esign_formats",
                ["odt", "pdf"],
            )

        # 2 ODT originals + 1 converted PDF that replaces docx
        self.assertEqual(len(list(self.omail.objectIds())), 3)

        # At least 1 converted content page + 1 barcode page
        pdf_file = self.omail.values()[-1]
        self.assertTrue(pdf_file.file.filename.endswith(".pdf"))
        page_count = _pdf_page_count(pdf_file.file.data)
        self.assertGreaterEqual(page_count, 2)

        # Check all required attributes
        self.assertTrue(pdf_file.to_sign)
        self.assertFalse(pdf_file.signed)
        self.assertTrue(pdf_file.to_approve)
        self.assertTrue(pdf_file.approved)
        self.assertFalse(pdf_file.to_print)
        self.assertEqual(pdf_file.content_category, "plone-annexes_types_-_outgoing_dms_files_-_outgoing-dms-file")
        self.assertFalse(hasattr(pdf_file, "conv_from_uid"))


class TestDmsAppendixFilePrintableAdapter(unittest.TestCase, ImioTestHelpers):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        self.change_user("siteadmin")
        self.omail = get_object(oid="reponse1", ptype="dmsoutgoingmail")
        self.category = calculate_category_id(
            self.portal["annexes_types"]["outgoing_appendix_files"]["outgoing-appendix-file"])

    def _add_appendix(self, filename):
        """Add an appendix file from the batchimport files"""
        with open("%s/batchimport/toprocess/incoming-mail/%s" % (PRODUCT_DIR, filename), "rb") as fo:
            return createContentInContainer(self.omail, "dmsappendixfile", content_category=self.category,
                                            file=NamedBlobFile(fo.read(), filename=filename))

    def test_is_printable(self):
        pdf = self._add_appendix(u"in-courrier2.pdf")
        self.assertTrue(DmsAppendixFilePrintableAdapter(pdf).is_printable)
        self.assertIsNotNone(pdf.to_print)
        # a non pdf appendix cannot be set to print
        odt = self._add_appendix(u"in-courrier3.odt")
        self.assertFalse(DmsAppendixFilePrintableAdapter(odt).is_printable)
        self.assertIsNone(odt.to_print)
        self.assertIsNone(self.omail.categorized_elements[odt.UID()]["to_print"])
        # even when clicking on the icon
        self.portal.REQUEST.form["iconified-value"] = "true"
        odt.restrictedTraverse("@@iconified-print")()
        self.assertIsNone(odt.to_print)
        # the file is replaced by a pdf: to_print can be set again
        odt.file = NamedBlobFile(pdf.file.data, filename=u"in-courrier2.pdf")
        zope.event.notify(ObjectModifiedEvent(odt))
        self.assertTrue(DmsAppendixFilePrintableAdapter(odt).is_printable)
        self.assertIsNotNone(odt.to_print)


class TestDmsCategorizedObjectInfoAdapter(unittest.TestCase, ImioTestHelpers):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        self.change_user("siteadmin")

    def test_appendix_infos(self):
        # a sign request only contains appendices
        request, files = create_sign_request(self.portal, oid="sr-infos")
        afile = files[0]
        self.assertIsInstance(getAdapter(afile, IIconifiedInfos), DmsCategorizedObjectInfoAdapter)
        afile.esigned = True
        update_categorized_elements(request, afile, get_category_object(afile, afile.content_category))
        infos = request.categorized_elements[afile.UID()]
        self.assertTrue(infos["esigned"])
        self.assertEqual(infos["scan_id"], "012999900000601")
        self.assertIsNone(infos["conv_from_uid"])


class TestSignRequestApprovalAdapter(unittest.TestCase, ImioTestHelpers):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        self.pw = self.portal.portal_workflow
        self.change_user("admin")
        # sign_request with two signers (dirg then bourgmestre) and two files to approve
        self.request, self.files = create_sign_request(self.portal, oid="sr", nb_files=2)
        self.approval = SignRequestApprovalAdapter(self.request)

    def test_after_approval_states(self):
        self.assertEqual(self.approval.after_approval_states, ("to_be_signed", "signed", "closed"))

    def test_is_state_after_or_approve(self):
        self.assertFalse(self.approval.is_state_after_or_approve())  # created
        self.pw.doActionFor(self.request, "propose_to_approve")
        self.assertTrue(self.approval.is_state_after_or_approve())  # to_approve

    def test_start_approval_process(self):
        self.assertIsNone(self.approval.current_nb)
        self.pw.doActionFor(self.request, "propose_to_approve")
        self.assertEqual(self.approval.current_nb, 0)
        self.assertEqual([level[0]["status"] for level in self.approval.annot["approval"]], ["p", "w"])

    def test_approve_file(self):
        self.pw.doActionFor(self.request, "propose_to_approve")
        self.assertEqual(self.approval.current_nb, 0)
        for afile in self.files:
            self.approval.approve_file(afile, "dirg")
        self.assertEqual(self.approval.current_nb, 1)
        for afile in self.files:
            self.approval.approve_file(afile, "bourgmestre")
        self.assertEqual(self.approval.current_nb, -1)

    def test_add_mail_files_to_session(self):
        # uploaded files have no scan_id: they get one when added to the session
        self.request.esign = True
        for afile in self.files:
            afile.scan_id = None
            afile.reindexObject(idxs=["scan_id"])
        self.pw.doActionFor(self.request, "propose_to_approve")
        for signer in ("dirg", "bourgmestre"):
            for afile in self.files:
                self.approval.approve_file(afile, signer)
        self.assertEqual(len(get_session_annotation()["sessions"]), 1)
        scan_id = self.files[0].scan_id
        self.assertEqual(len(scan_id), 15)
        # signed files coming back from the amqp consumer are found by scan_id
        brains = self.portal.portal_catalog(portal_type=["dmsommainfile", "dmsappendixfile"], scan_id=scan_id)
        self.assertEqual(sorted(b.UID for b in brains), sorted(f.UID() for f in self.files))

    def test_roles(self):
        self.assertEqual(self.approval.roles, {})
        self.pw.doActionFor(self.request, "propose_to_approve")
        self.assertEqual(self.approval.roles, {"dirg": ("Reader", "Reviewer", "Editor")})


class TestOMItemOrderProvider(unittest.TestCase, ImioTestHelpers):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        self.change_user("siteadmin")

    def test_get_item_order(self):
        """OMItemOrderProvider returns dmsommainfile recent-first, then dmsappendixfile by title."""
        ct = self.portal["annexes_types"]["outgoing_dms_files"]["outgoing-dms-file"]
        omail = sub_create(self.portal["outgoing-mail"], "dmsoutgoingmail", datetime.now(), "om-order")

        filename = u"Réponse salle.odt"
        # titles chosen so creation order and alphabetical order differ, with mixed case
        # and with numbers, to check the natural sort ("annexe2" before "annexe10")
        titles = [u"Main first", u"zeta annex", u"Main second", u"Alpha annex", u"annexe10", u"annexe2"]
        ptypes = ["dmsommainfile", "dmsappendixfile", "dmsommainfile", "dmsappendixfile",
                  "dmsappendixfile", "dmsappendixfile"]
        created = []
        for i, ptype in enumerate(ptypes):
            with open("%s/batchimport/toprocess/outgoing-mail/%s" % (PRODUCT_DIR, filename), "rb") as fo:
                obj = createContentInContainer(
                    omail,
                    ptype,
                    id="order-file%s" % i,
                    title=titles[i],
                    scan_id="012999900000601",
                    file=NamedBlobFile(fo.read(), filename=filename),
                    content_category=calculate_category_id(ct),
                )
                created.append(obj)

        main0, zeta_annex, main2, alpha_annex, annexe10, annexe2 = created
        order = getAdapter(omail, IItemOrderProvider).get_item_order()

        # mainfiles: reversed, so main2 comes before main0
        self.assertLess(order[main2.UID()], order[main0.UID()])
        # appendixfiles: alphabetical on title, case insensitive, so "Alpha" comes before
        # "zeta", the opposite of their creation order
        self.assertLess(order[alpha_annex.UID()], order[zeta_annex.UID()])
        # appendixfiles are naturally sorted: "annexe2" before "annexe10"
        self.assertLess(order[annexe2.UID()], order[annexe10.UID()])
        # all mainfiles before all appendixfiles
        self.assertLess(order[main0.UID()], order[alpha_annex.UID()])

        # pdf files split from a mailed document: newest group first, in title (recipient) order
        split = []
        for title in (u"Main first_01", u"Main first_02"):
            with open("%s/batchimport/toprocess/outgoing-mail/%s" % (PRODUCT_DIR, filename), "rb") as fo:
                split.append(createContentInContainer(
                    omail,
                    "dmsommainfile",
                    title=title,
                    scan_id="012999900000601",
                    file=NamedBlobFile(fo.read(), filename=filename),
                    content_category=calculate_category_id(ct),
                    conv_from_uid=main0.UID(),
                ))
        order = getAdapter(omail, IItemOrderProvider).get_item_order()
        self.assertEqual(sorted([main0, main2] + split, key=lambda obj: order[obj.UID()]),
                         split + [main2, main0])

        # a sign request only holds appendix files, ordered the same way
        request, files = create_sign_request(self.portal, oid="sr-order", nb_files=2)
        order = getAdapter(request, IItemOrderProvider).get_item_order()
        self.assertEqual([order[f.UID()] for f in files], [0, 1])
