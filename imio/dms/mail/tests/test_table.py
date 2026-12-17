# -*- coding: utf-8 -*-
from collective.contact.plonegroup.browser.tables import SubOrganizationsTable
from collective.contact.plonegroup.config import get_registry_organizations
from collective.dms.basecontent.browser.listing import CategorizedContent
from collective.dms.basecontent.browser.listing import VersionsTable
from collective.dms.mailcontent.dmsmail import internalReferenceOutgoingMailDefaultValue
from collective.iconifiedcategory.utils import calculate_category_id
from collective.task.browser.table import TasksTable
from datetime import datetime
from imio.dms.mail import PRODUCT_DIR
from imio.dms.mail.adapters import SignRequestApprovalAdapter
from imio.dms.mail.browser.table import AssignedGroupColumn
from imio.dms.mail.browser.table import EnquirerColumn
from imio.dms.mail.browser.table import IMVersionsTable
from imio.dms.mail.browser.table import IMVersionsTitleColumn
from imio.dms.mail.browser.table import OMVersionsTable
from imio.dms.mail.browser.table import OrgaPrettyLinkWithAdditionalInfosColumn
from imio.dms.mail.browser.table import SignRequestVersionsTable
from imio.dms.mail.browser.views import ApprovalTableView
from imio.dms.mail.Extensions.demo import activate_signing
from imio.dms.mail.testing import change_user
from imio.dms.mail.testing import create_sign_request
from imio.dms.mail.testing import DMSMAIL_INTEGRATION_TESTING
from imio.dms.mail.utils import DummyView
from imio.dms.mail.utils import sub_create
from imio.esign.config import set_esign_registry_enabled
from imio.esign.utils import create_session
from imio.helpers.content import get_object
from persistent.list import PersistentList
from plone import api
from plone.dexterity.utils import createContentInContainer
from plone.namedfile.file import NamedBlobFile
from z3c.relationfield.relation import RelationValue
from z3c.table.interfaces import IColumn
from zope.component import getMultiAdapter
from zope.component import getUtility
from zope.intid.interfaces import IIntIds

import unittest


class TestTable(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        # you'll want to use this to set up anything you need for your tests
        # below
        self.portal = self.layer["portal"]
        change_user(self.portal)

    def test_VersionsTitleColumn(self):
        category = self.portal["annexes_types"]["incoming_dms_files"]["incoming-dms-file"]
        icon_name = category.unrestrictedTraverse("@@images").scale(scale="listing").__name__
        imail = sub_create(self.portal["incoming-mail"], "dmsincomingmail", datetime.now(), "my-id")
        filename = "Réponse salle.odt"
        with open("%s/batchimport/toprocess/outgoing-mail/%s" % (PRODUCT_DIR, filename), "rb") as fo:
            file1 = createContentInContainer(
                imail,
                "dmsmainfile",
                id="testid1",
                title="title",
                scan_id="123456789",
                content_category=calculate_category_id(category),
                file=NamedBlobFile(
                    fo.read(),
                    filename=filename,
                ),
            )
        # Cannot use scan_date because toLocalizedTime causes error in test
        brains = self.portal.portal_catalog(portal_type="dmsmainfile", id="testid1")
        self.assertEqual(len(brains), 1)
        table = VersionsTable(imail, self.portal.REQUEST, "dmsmainfile")
        col = IMVersionsTitleColumn(self.portal, self.portal.REQUEST, table)
        cc = CategorizedContent(imail, brains[0])
        formatted_date = cc.toLocalizedTime(cc.creation_date, long_format=1)
        self.assertEqual(
            col.getLinkTitle(cc),
            "⏺ Nom du fichier = Réponse salle.odt\n⏺ Identifiant de scan = 123456789\n"
            "⏺ Date de création = {}".format(formatted_date),
        )
        self.assertEqual(
            col.renderCell(cc),
            '<a class="version-link" href="{0}" alt="⏺ Nom du fichier = Réponse salle.odt\n⏺ Identifiant de scan = '
            '123456789\n⏺ Date de création = {1}" title="⏺ Nom du fichier = Réponse salle.odt\n⏺ Identifiant de scan ='
            ' 123456789\n⏺ Date de création = {1}">'
            '<img src="annexes_types/incoming_dms_files/incoming-dms-file/@@images/{2}" '
            'alt="Fichier ged CE" title="Fichier ged CE" /> '
            'title</a><p class="discreet"></p>'.format(file1.absolute_url(), formatted_date, icon_name),
        )

    def test_AssignedGroupColumn(self):
        group0 = get_registry_organizations()[0]
        imail = sub_create(self.portal["incoming-mail"], "dmsincomingmail", datetime.now(), "my-id")
        task = createContentInContainer(imail, "task", id="testid1", assigned_group=group0)
        table = TasksTable(imail, self.portal.REQUEST)
        col = getMultiAdapter((imail, self.portal.REQUEST, table), IColumn, name="AssignedGroupColumn")
        self.assertIsInstance(col, AssignedGroupColumn)
        self.assertEqual(col.renderCell(task), "Direction générale")

    def test_EnquirerColumn(self):
        task = get_object(oid="courrier1", ptype="dmsincomingmail")["tache1"]
        table = TasksTable(task.__parent__, self.portal.REQUEST)
        col = getMultiAdapter((task.__parent__, self.portal.REQUEST, table), IColumn, name="EnquirerColumn")
        self.assertIsInstance(col, EnquirerColumn)
        self.assertEqual(col.renderCell(task), "Direction générale")
        task.enquirer = None
        self.assertEqual(col.renderCell(task), "")

    def test_OrgaPrettyLinkWithAdditionalInfosColumn(self):
        pgof = self.portal["contacts"]["plonegroup-organization"]
        table = SubOrganizationsTable(pgof, self.portal.REQUEST)
        col = getMultiAdapter((pgof, self.portal.REQUEST, table), IColumn, name="Title")
        self.assertIsInstance(col, OrgaPrettyLinkWithAdditionalInfosColumn)
        brain = self.portal.portal_catalog(UID=pgof["direction-generale"].UID())[0]
        rendered = col.renderCell(brain)
        self.assertIn("Direction générale", rendered)
        # no extra fields (id, UID, description)
        self.assertNotIn(brain.UID, rendered.split("href=")[-1])

    def test_BaseVersionsTable(self):
        imail = get_object(oid="courrier1", ptype="dmsincomingmail")
        table = IMVersionsTable(imail, self.portal.REQUEST, None)
        self.assertListEqual(
            [cc.UID for cc in table.values],
            [obj.UID() for obj in imail.objectValues() if obj.portal_type == "dmsmainfile"],
        )
        self.assertFalse(table.is_edit_mode())
        names = [col.__name__ for col in table.setUpColumns()]
        self.assertIn("filesize-column", names)
        self.assertIn("action-column", names)
        # edit mode: useless columns are removed
        self.portal.REQUEST["ACTUAL_URL"] = "{}/edit".format(imail.absolute_url())
        table = IMVersionsTable(imail, self.portal.REQUEST, None)
        self.assertTrue(table.is_edit_mode())
        names = [col.__name__ for col in table.setUpColumns()]
        self.assertNotIn("filesize-column", names)
        self.assertNotIn("action-column", names)

    def test_SignRequestVersionsTable(self):
        activate_signing(self.portal)
        request, files = create_sign_request(self.portal, oid="sr-versions")
        table = SignRequestVersionsTable(request, request.REQUEST, None)
        # attributes read by SessionIdColumn.renderCell
        self.assertIsInstance(table.approval, SignRequestApprovalAdapter)
        self.assertIn("sessions", table._session_annotation)
        # SessionIdColumn is removed when the request doesn't belong to multiple sessions
        self.assertNotIn("session-id-column", [col.__name__ for col in table.setUpColumns()])
        signers = [("agent", "agent@macommune.be", "Test Agent", "Agent")]
        sid0, _session = create_session(signers, discriminators=("sign_request",))
        sid1, _session = create_session(signers, discriminators=("sign_request",))
        table.approval.annot["session_ids"] = PersistentList([sid0, sid1])
        self.assertIn("session-id-column", [col.__name__ for col in table.setUpColumns()])
        # SessionIdColumn is removed when eSignature is disabled
        set_esign_registry_enabled(False)
        self.assertNotIn("session-id-column", [col.__name__ for col in table.setUpColumns()])

    def test_OMVersionsTable(self):
        activate_signing(self.portal)
        omail = get_object(oid="reponse1", ptype="dmsoutgoingmail")
        table = OMVersionsTable(omail, omail.REQUEST, None)
        # ApprovedColumn is removed when no approvers are configured for this mail
        self.assertEqual(table.approval.approvers, [])
        self.assertNotIn("approved-column", [col.__name__ for col in table.setUpColumns()])
        table.approval.annot["approvers"] = PersistentList([PersistentList(["dirg"])])
        self.assertIn("approved-column", [col.__name__ for col in table.setUpColumns()])

    def test_ApprovalTable_sign_request(self):
        # sign_request with two signers (dirg, bourgmestre) and two appendix files to approve
        request, files = create_sign_request(self.portal, oid="sr-table", nb_files=2)
        view = ApprovalTableView(request, request.REQUEST)
        view.update()
        table = view.table
        # filename column + one column per signer
        self.assertEqual(len(table.columns), 3)
        self.assertEqual(table.values, files)
        self.assertEqual(table.columns[1].userid, "dirg")
        self.assertEqual(table.columns[2].userid, "bourgmestre")
        # unchecked then checked after approval
        self.assertEqual(
            table.columns[1].renderCell(files[0]),
            '<input type="checkbox" name="approvals.%s.dirg"  />' % files[0].UID(),
        )
        api.content.transition(obj=request, transition="propose_to_approve")
        table.approval.approve_file(files[0], "dirg")
        self.assertEqual(
            table.columns[1].renderCell(files[0]),
            '<input type="checkbox" name="approvals.%s.dirg" checked="checked" />' % files[0].UID(),
        )

    def test_ApprovalTable(self):
        activate_signing(self.portal)

        # Create outgoing mail with two eSign signers and two files to approve
        intids = getUtility(IIntIds)
        pgof = self.portal["contacts"]["plonegroup-organization"]
        pf = self.portal["contacts"]["personnel-folder"]
        params = {
            "title": "Courrier sortant test",
            "internal_reference_no": internalReferenceOutgoingMailDefaultValue(
                DummyView(self.portal, self.portal.REQUEST)
            ),
            "mail_type": "courrier",
            "treating_groups": pgof["direction-generale"]["grh"].UID(),
            "recipients": [RelationValue(intids.getId(self.portal["contacts"]["jeancourant"]))],
            "assigned_user": "agent",
            "sender": self.portal["contacts"]["jeancourant"]["agent-electrabel"].UID(),
            "send_modes": "post",
            "signers": [
                {
                    "number": 1,
                    "signer": pf["dirg"]["directeur-general"].UID(),
                    "approvings": ["_themself_"],
                    "editor": True,
                },
                {
                    "number": 2,
                    "signer": pf["bourgmestre"]["bourgmestre"].UID(),
                    "approvings": ["_themself_", pf["chef"].UID()],
                    "editor": False,
                },
            ],
            "esign": True,
        }
        omail = sub_create(self.portal["outgoing-mail"], "dmsoutgoingmail", datetime.now(), "om", **params)

        filename = "Réponse salle.odt"
        ct = self.portal["annexes_types"]["outgoing_dms_files"]["outgoing-dms-file"]
        files = []
        for i in range(2):
            with open("%s/batchimport/toprocess/outgoing-mail/%s" % (PRODUCT_DIR, filename), "rb") as fo:
                file_object = NamedBlobFile(fo.read(), filename=filename)
                files.append(
                    createContentInContainer(
                        omail,
                        "dmsommainfile",
                        id="file%s" % i,
                        scan_id="012999900000601",
                        file=file_object,
                        content_category=calculate_category_id(ct),
                    )
                )

        view = ApprovalTableView(
            omail,
            omail.REQUEST,
        )
        view.update()
        table = view.table

        # Test table
        self.assertEqual(len(table.columns), 3)
        self.assertEqual(table.values, files)

        # Test column FileName
        filename_col = table.columns[0]
        self.assertEqual(filename_col.header, "File name")
        self.assertEqual(filename_col.renderCell(files[0]), "R\xe9ponse salle.odt")
        self.assertEqual(filename_col.renderCell(files[1]), "R\xe9ponse salle.odt")

        # Test column Signer
        signer_col1 = table.columns[1]
        self.assertEqual(signer_col1.header, "Maxime DG")
        self.assertEqual(signer_col1.userid, "dirg")
        self.assertEqual(
            signer_col1.renderCell(files[0]), '<input type="checkbox" name="approvals.%s.dirg"  />' % files[0].UID()
        )
        self.assertEqual(
            signer_col1.renderCell(files[1]), '<input type="checkbox" name="approvals.%s.dirg"  />' % files[1].UID()
        )

        signer_col2 = table.columns[2]
        self.assertEqual(signer_col2.header, "Paul BM")
        self.assertEqual(signer_col2.userid, "bourgmestre")
        self.assertEqual(
            signer_col2.renderCell(files[0]),
            '<input type="checkbox" name="approvals.%s.bourgmestre"  />' % files[0].UID(),
        )
        self.assertEqual(
            signer_col2.renderCell(files[1]),
            '<input type="checkbox" name="approvals.%s.bourgmestre"  />' % files[1].UID(),
        )

        api.content.transition(obj=omail, transition="propose_to_approve")
        table.approval.approve_file(files[0], "dirg")
        self.assertEqual(
            signer_col1.renderCell(files[0]),
            '<input type="checkbox" name="approvals.%s.dirg" checked="checked" />' % files[0].UID(),
        )

        # Test form
        self.assertTrue(table.approval.is_file_approved(files[0].UID(), nb=0))
        self.assertFalse(table.approval.is_file_approved(files[1].UID(), nb=0))
        self.assertFalse(table.approval.is_file_approved(files[0].UID(), nb=1))
        self.assertFalse(table.approval.is_file_approved(files[1].UID(), nb=1))

        # Approve more files
        form_data = {
            "form.button.Save": "Save",
            "approvals.%s.dirg" % files[0].UID(): "on",
            "approvals.%s.dirg" % files[1].UID(): "on",
            # bourgmestre checkbox not checked for file[0]
            "approvals.%s.bourgmestre" % files[1].UID(): "on",
        }
        table.request.form = form_data
        view()
        self.assertTrue(table.approval.is_file_approved(files[0].UID(), nb=0))
        self.assertTrue(table.approval.is_file_approved(files[1].UID(), nb=0))
        self.assertFalse(table.approval.is_file_approved(files[0].UID(), nb=1))
        self.assertTrue(table.approval.is_file_approved(files[1].UID(), nb=1))

        # Assert annotation approved_by
        approval = table.approval
        # files[0] at level dirg was approved by a direct adapter call above: signer kept
        self.assertEqual(approval.annot["approval"][0][0]["approved_by"], "dirg")
        # files[1] at levels dirg and bourgmestre were approved via the form: current user
        self.assertEqual(approval.annot["approval"][0][1]["approved_by"], "siteadmin")
        self.assertEqual(approval.annot["approval"][1][1]["approved_by"], "siteadmin")

        # Unapprove files in a weird pattern
        form_data = {
            "form.button.Save": "Save",
            "approvals.%s.dirg" % files[0].UID(): "on",
            # dirg checkbox not checked for file[1]
            # bourgmestre checkbox not checked for file[0]
            "approvals.%s.bourgmestre" % files[1].UID(): "on",
        }
        table.request.form = form_data
        view()
        self.assertTrue(table.approval.is_file_approved(files[0].UID(), nb=0))
        self.assertFalse(table.approval.is_file_approved(files[1].UID(), nb=0))
        self.assertFalse(table.approval.is_file_approved(files[0].UID(), nb=1))
        self.assertTrue(table.approval.is_file_approved(files[1].UID(), nb=1))

        # Cancel form
        form_data = {
            "form.button.Cancel": "Cancel",
            "approvals.%s.dirg" % files[0].UID(): "on",
            "approvals.%s.dirg" % files[1].UID(): "on",
            "approvals.%s.bourgmestre" % files[0].UID(): "on",
            "approvals.%s.bourgmestre" % files[1].UID(): "on",
        }
        table.request.form = form_data
        view()
        self.assertTrue(table.approval.is_file_approved(files[0].UID(), nb=0))
        self.assertFalse(table.approval.is_file_approved(files[1].UID(), nb=0))
        self.assertFalse(table.approval.is_file_approved(files[0].UID(), nb=1))
        self.assertTrue(table.approval.is_file_approved(files[1].UID(), nb=1))
