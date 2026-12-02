# -*- coding: utf-8 -*-
from collective.contact.plonegroup.config import get_registry_organizations
from collective.iconifiedcategory.utils import calculate_category_id
from datetime import datetime
from imio.dms.mail import AUC_RECORD
from imio.dms.mail import CONTACTS_PART_SUFFIX
from imio.dms.mail import CREATING_GROUP_SUFFIX
from imio.dms.mail import PRODUCT_DIR
from imio.dms.mail.adapters import OMApprovalAdapter
from imio.dms.mail.browser.reply_form import ReplyForm
from imio.dms.mail.browser.task import TaskEdit
from imio.dms.mail.dmsmail import AssignedUserValidator
from imio.dms.mail.dmsmail import creating_group_filter
from imio.dms.mail.dmsmail import creating_group_filter_default
from imio.dms.mail.dmsmail import CustomAddForm
from imio.dms.mail.dmsmail import filter_dmsincomingmail_assigned_users
from imio.dms.mail.dmsmail import filter_dmsoutgoingmail_assigned_users
from imio.dms.mail.dmsmail import IMEdit
from imio.dms.mail.dmsmail import IMView
from imio.dms.mail.dmsmail import OMCustomAddForm
from imio.dms.mail.dmsmail import OMEdit
from imio.dms.mail.dmsmail import recipients_filter_default
from imio.dms.mail.testing import DMSMAIL_INTEGRATION_TESTING
from imio.dms.mail.utils import sub_create
from imio.helpers.content import get_object
from imio.helpers.test_helpers import ImioTestHelpers
from plone import api
from plone.app.testing import logout
# from plone.app.testing import setRoles
# from plone.app.testing import TEST_USER_ID
from plone.dexterity.utils import createContentInContainer
from plone.namedfile.file import NamedBlobFile
from z3c.relationfield.relation import RelationValue
from zc.relation.interfaces import ICatalog
from zope.component import getUtility
from zope.interface import Invalid
from zope.intid.interfaces import IIntIds
from zope.lifecycleevent import modified

from mock import patch

import unittest


class TestDmsmail(unittest.TestCase, ImioTestHelpers):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        self.change_user("siteadmin")
        self.pgof = self.portal["contacts"]["plonegroup-organization"]
        self.intids = getUtility(IIntIds)

    def test_creating_group_filter(self):
        self.change_user("encodeur")
        self.assertIsNone(creating_group_filter(self.portal))
        self.assertIsNone(creating_group_filter_default(self.portal))
        # we activate contact group encoder
        api.portal.set_registry_record("imio.dms.mail.browser.settings.IImioDmsMailConfig.contact_group_encoder", True)
        self.assertEqual(len(creating_group_filter(self.portal)), 1)
        self.assertEqual(creating_group_filter(self.portal)._terms[0].value, None)
        self.assertIsNone(creating_group_filter_default(self.portal))
        # we add a user in groups
        selected_orgs = get_registry_organizations()[0:2]
        api.group.add_user(groupname="{}_{}".format(selected_orgs[0], CREATING_GROUP_SUFFIX), username="chef")
        api.group.add_user(groupname="{}_{}".format(selected_orgs[1], CREATING_GROUP_SUFFIX), username="chef")
        self.assertEqual(
            creating_group_filter(self.portal)._terms[1].value, u'{{"assigned_group": "{}"}}'.format(selected_orgs[0])
        )
        self.assertIsNone(creating_group_filter_default(self.portal))
        # we add the connected user in group
        self.add_principal_to_groups("encodeur", ["{}_{}".format(selected_orgs[1], CREATING_GROUP_SUFFIX)])
        self.assertEqual(
            creating_group_filter_default(self.portal), u'{{"assigned_group": "{}"}}'.format(selected_orgs[1])
        )
        # user logout
        logout()
        self.assertIsNone(creating_group_filter_default(self.portal))

    def test_filter_dmsincomingmail_assigned_users(self):
        self.assertEqual(len(filter_dmsincomingmail_assigned_users(None)), 0)
        selected_orgs = get_registry_organizations()
        voc = filter_dmsincomingmail_assigned_users(selected_orgs[0])
        self.assertListEqual([t.title for t in voc._terms], [])  # direction generale => no user
        voc = filter_dmsincomingmail_assigned_users(selected_orgs[1])
        self.assertListEqual([t.title for t in voc._terms], [u"Fred Agent", u"Jean Encodeur"])

    def test_TreatingGroupsVocabulary(self):
        from imio.dms.mail.dmsmail import TreatingGroupsVocabulary

        voc_inst = TreatingGroupsVocabulary()
        voc = voc_inst(self.portal)
        self.assertEquals(len([t for t in voc]), 12)
        self.assertNotEqual(len(voc), 12)  # len = full vocabulary with hidden terms

    def test_RecipientGroupsVocabulary(self):
        from imio.dms.mail.dmsmail import RecipientGroupsVocabulary

        voc_inst = RecipientGroupsVocabulary()
        voc = voc_inst(self.portal)
        self.assertEquals(len([t for t in voc]), 12)
        self.assertNotEqual(len(voc), 12)  # len = full vocabulary with hidden terms

    def test_IM_Title(self):
        imail1 = get_object(oid="courrier1", ptype="dmsincomingmail")
        self.assertEquals(imail1.Title(), "E0001 - Courrier 1")
        imail = sub_create(
            self.portal["incoming-mail"], "dmsincomingmail", datetime.now(), "my-id", **{"title": u"Test with auto ref"}
        )
        self.assertEquals(imail.Title(), "E0010 - Test with auto ref")

    def test_ImioDmsIncomingMailWfConditionsAdapter_can_do_transition0(self):
        imail = sub_create(self.portal["incoming-mail"], "dmsincomingmail", datetime.now(), "my-id")
        self.assertEqual(api.content.get_state(imail), "created")
        adapted = imail.wf_conditions()
        # no treating_group nor title: NOK
        self.assertFalse(adapted.can_do_transition("propose_to_agent"))
        # tg ok, state ok, assigner_user nok but auc ok: OK
        imail.title = u"test"
        imail.treating_groups = get_registry_organizations()[0]
        self.assertTrue(adapted.can_do_transition("propose_to_agent"))
        # tg ok, state ok, assigner_user nok, auc nok: NOK
        self.change_user("encodeur")
        api.portal.set_registry_record(AUC_RECORD, "mandatory")
        self.assertFalse(adapted.can_do_transition("propose_to_agent"))
        # tg ok, state ok, assigner_user nok, auc ok: OK
        api.portal.set_registry_record(AUC_RECORD, "no_check")
        self.assertTrue(adapted.can_do_transition("propose_to_agent"))
        # tg ok, state ok, assigner_user ok, auc nok: OK
        imail.assigned_user = "chef"
        api.portal.set_registry_record(AUC_RECORD, "mandatory")
        self.assertTrue(adapted.can_do_transition("propose_to_agent"))
        # WE DO TRANSITION
        api.content.transition(imail, "propose_to_agent")
        self.assertEqual(api.content.get_state(imail), "proposed_to_agent")
        # tg ok, state ok, (assigner_user nok, auc nok): OK
        imail.assigned_user = None
        self.assertTrue(adapted.can_do_transition("back_to_creation"))
        self.assertTrue(adapted.can_do_transition("back_to_manager"))
        self.assertFalse(adapted.can_do_transition("unknown"))

    def test_ImioDmsIncomingMailWfConditionsAdapter_can_close(self):
        imail = sub_create(
            self.portal["incoming-mail"], "dmsincomingmail", datetime.now(), "my-id", **{"title": u"test"}
        )
        self.assertEqual(api.content.get_state(imail), "created")
        adapted = imail.wf_conditions()
        imail.treating_groups = get_registry_organizations()[0]  # direction-generale
        self.assertTrue(adapted.can_do_transition("propose_to_agent"))
        api.content.transition(imail, "propose_to_agent")
        self.change_user("agent")
        self.assertIsNone(imail.sender)
        self.assertIsNone(imail.mail_type)
        self.assertFalse(adapted.can_close())
        intids = getUtility(IIntIds)
        imail.sender = [RelationValue(intids.getId(self.portal.contacts["electrabel"]))]
        imail.mail_type = u"courrier"
        self.assertFalse(adapted.can_close())  # not part of treating group editors
        self.add_principal_to_groups("agent", ["{}_editeur".format(imail.treating_groups)])
        self.assertTrue(adapted.can_close())

    def test_reply_to(self):
        catalog = getUtility(ICatalog)
        imail1 = get_object(oid="courrier1", ptype="dmsincomingmail")
        imail2 = get_object(oid="courrier2", ptype="dmsincomingmail")
        omail1 = get_object(oid="reponse1", ptype="dmsoutgoingmail")
        omail2 = get_object(oid="reponse2", ptype="dmsoutgoingmail")
        omail1.reply_to = [
            RelationValue(self.intids.getId(imail1)),
            RelationValue(self.intids.getId(imail2)),
            RelationValue(self.intids.getId(omail2)),
        ]
        modified(omail1)
        self.assertEqual(len(omail1.reply_to), 3)
        omail_intid = self.intids.queryId(omail1)
        query = {"from_id": omail_intid, "from_attribute": "reply_to"}

        linked = set([rel.to_object for rel in catalog.findRelations(query)])
        self.assertSetEqual(set([imail1, imail2, omail2]), linked)

    def clean_request(self):
        for key in ("_hide_irn", "_auto_ref"):
            if key in self.request:
                self.request.other.pop(key)

    def om_params(self, view):
        return {
            "IDublinCore.title": u"test",
            "internal_reference_no": view.widgets["internal_reference_no"].value,
            # 'sender': self.c1, 'recipients': [self.c1]
        }

    def test_add_edit(self):
        # Based on test_settings from collective.dms.mailcontent
        self.change_user("encodeur")
        # check default config
        self.assertEquals(
            api.portal.get_registry_record(
                "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_number"
            ),
            10,
        )
        self.assertEquals(
            api.portal.get_registry_record(
                "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_talexpression"
            ),
            u"python:'S%04d'%int(number)",
        )
        self.assertEquals(
            api.portal.get_registry_record(
                "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_edit_irn"
            ),
            u"hide",
        )
        self.assertTrue(
            api.portal.get_registry_record(
                "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_increment_number"
            )
        )
        self.assertTrue(
            api.portal.get_registry_record(
                "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_today_mail_date"
            )
        )
        self.assertEquals(
            api.portal.get_registry_record("imio.dms.mail.browser.settings.IImioDmsMailConfig.due_date_extension"), 0
        )

        # testing IM views: default parameters
        self.request = self.portal["incoming-mail"].REQUEST
        add = CustomAddForm(self.portal["incoming-mail"], self.request)
        add.portal_type = "dmsincomingmail"
        add.update()
        self.assertEquals(add.widgets["ITask.due_date"].value, ("", "", ""))
        # set due_date_extension to 15
        api.portal.set_registry_record("imio.dms.mail.browser.settings.IImioDmsMailConfig.due_date_extension", 15)
        self.request = self.portal["incoming-mail"].REQUEST
        add = CustomAddForm(self.portal["incoming-mail"], self.request)
        add.portal_type = "dmsincomingmail"
        add.update()
        self.assertNotEquals(add.widgets["ITask.due_date"].value, ("", "", ""))

        # testing OM views: default parameters
        api.portal.set_registry_record(
            "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_edit_irn", u"show"
        )
        self.request = self.portal["outgoing-mail"].REQUEST
        add = OMCustomAddForm(self.portal["outgoing-mail"], self.request)
        add.portal_type = "dmsoutgoingmail"
        add.update()
        self.assertNotIn("_hide_irn", self.request.keys())
        self.assertNotIn("_auto_ref", self.request.keys())
        self.assertEquals(add.widgets["internal_reference_no"].mode, "input")  # not hidden
        self.assertEquals(add.widgets["internal_reference_no"].value, u"S0010")
        obj = add.createAndAdd(self.om_params(add))
        om = api.content.find(self.portal["outgoing-mail"], id=obj.id)[0].getObject()
        self.assertFalse(hasattr(om, "_auto_ref"))
        self.assertEquals(
            api.portal.get_registry_record(
                "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_number"
            ),
            11,
        )
        self.clean_request()
        edit = OMEdit(om, self.request)
        edit.update()
        self.assertNotIn("_hide_irn", self.request.keys())
        self.assertNotIn("_auto_ref", self.request.keys())
        self.assertEquals(edit.widgets["internal_reference_no"].mode, "input")  # not hidden
        self.clean_request()

        # set outgoingmail_increment_number to False
        # => no number incrementation because irn field is editable
        api.portal.set_registry_record(
            "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_increment_number", False
        )
        add.update()
        self.assertNotIn("_hide_irn", self.request.keys())
        self.assertEquals(self.request["_auto_ref"], False)
        self.assertEquals(add.widgets["internal_reference_no"].mode, "input")  # not hidden
        self.assertEquals(add.widgets["internal_reference_no"].value, u"S0011")
        obj = add.createAndAdd(self.om_params(add))
        om = api.content.find(self.portal["outgoing-mail"], id=obj.id)[0].getObject()
        self.assertEquals(om._auto_ref, False)
        self.assertEquals(
            api.portal.get_registry_record(
                "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_number"
            ),
            11,
        )  # No increment
        self.clean_request()
        edit = OMEdit(om, self.request)
        edit.update()
        self.assertNotIn("_hide_irn", self.request.keys())
        self.assertEquals(self.request["_auto_ref"], False)
        self.assertEquals(edit.widgets["internal_reference_no"].mode, "input")  # not hidden
        self.clean_request()

        # set outgoingmail_increment_number to False and outgoingmail_edit_irn to hide
        # => number incrementation because irn field is not editable
        api.portal.set_registry_record(
            "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_edit_irn", u"hide"
        )
        add.update()
        self.assertEquals(self.request["_hide_irn"], True)
        self.assertNotIn("_auto_ref", self.request.keys())
        self.assertEquals(add.widgets["internal_reference_no"].mode, "hidden")
        self.assertEquals(add.widgets["internal_reference_no"].value, u"")
        obj = add.createAndAdd(self.om_params(add))
        om = api.content.find(self.portal["outgoing-mail"], id=obj.id)[0].getObject()
        self.assertEquals(om.internal_reference_no, u"S0011")
        self.assertFalse(hasattr(om, "_auto_ref"))
        self.assertEquals(
            api.portal.get_registry_record(
                "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_number"
            ),
            12,
        )
        self.clean_request()
        edit = OMEdit(om, self.request)
        edit.update()
        self.assertEquals(self.request["_hide_irn"], True)
        self.assertNotIn("_auto_ref", self.request.keys())
        self.assertEquals(edit.widgets["internal_reference_no"].mode, "hidden")
        self.clean_request()

        # set outgoingmail_increment_number to False and outgoingmail_edit_irn to reply
        # => number incrementation because irn field is not editable
        api.portal.set_registry_record(
            "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_edit_irn", u"reply"
        )
        add.update()
        self.assertEquals(self.request["_hide_irn"], True)
        self.assertNotIn("_auto_ref", self.request.keys())
        self.assertEquals(add.widgets["internal_reference_no"].mode, "hidden")
        self.assertEquals(add.widgets["internal_reference_no"].value, u"")
        obj = add.createAndAdd(self.om_params(add))
        om = api.content.find(self.portal["outgoing-mail"], id=obj.id)[0].getObject()
        self.assertEquals(om.internal_reference_no, u"S0012")
        self.assertFalse(hasattr(om, "_auto_ref"))
        self.assertEquals(
            api.portal.get_registry_record(
                "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_number"
            ),
            13,
        )
        self.clean_request()
        edit = OMEdit(om, self.request)
        edit.update()
        # is not a response
        self.assertEquals(self.request["_hide_irn"], True)
        self.assertNotIn("_auto_ref", self.request.keys())
        self.assertEquals(edit.widgets["internal_reference_no"].mode, "hidden")
        self.clean_request()
        # is a response, workflow and initial state
        setattr(om, "_is_response", True)
        edit.update()
        self.assertEquals(api.content.get_state(om), "created")
        self.assertEquals(edit.is_initial_state(), True)
        self.assertNotIn("_hide_irn", self.request.keys())
        self.assertEquals(self.request["_auto_ref"], False)
        self.assertEquals(edit.widgets["internal_reference_no"].mode, "input")  # not hidden
        self.clean_request()
        # is a response, workflow and not initial state
        # add a file so it's possible to do transition
        filename = u"Réponse salle.odt"
        with open("%s/batchimport/toprocess/outgoing-mail/%s" % (PRODUCT_DIR, filename), "rb") as fo:
            createContentInContainer(om, "dmsommainfile", file=NamedBlobFile(fo.read(), filename=filename))
        api.content.transition(om, "propose_to_be_signed")
        edit.update()
        self.assertEquals(api.content.get_state(om), "to_be_signed")
        self.assertEquals(edit.is_initial_state(), False)
        self.assertEquals(self.request["_hide_irn"], True)
        self.assertNotIn("_auto_ref", self.request.keys())
        self.assertEquals(edit.widgets["internal_reference_no"].mode, "hidden")
        self.clean_request()

        # Testing reply view
        swde = self.portal.contacts["swde"]
        tg = get_registry_organizations()[0]
        im = api.content.create(
            container=self.portal["incoming-mail"],
            type="dmsincomingmail",
            id="im",
            title=u"I mail",
            sender=[RelationValue(self.intids.getId(swde))],
            external_reference_no=u"xx/1",
            treating_groups=tg,
        )
        api.portal.set_registry_record(
            "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_edit_irn", u"show"
        )
        api.portal.set_registry_record(
            "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_increment_number", True
        )
        reply = ReplyForm(im, self.request)
        reply.update()
        self.assertEquals(self.request["_irn"], "E0010")
        self.assertEquals(self.request["_hide_irn"], False)
        self.assertNotIn("_auto_ref", self.request.keys())
        self.assertEquals(reply.widgets["internal_reference_no"].mode, "input")  # not hidden
        self.assertEquals(reply.widgets["internal_reference_no"].value, u"S0013")
        obj = reply.createAndAdd(self.om_params(reply))
        om = api.content.find(self.portal["outgoing-mail"], id=obj.id)[0].getObject()
        self.assertFalse(hasattr(om, "_auto_ref"))
        self.assertEquals(om._is_response, True)
        self.assertEquals(
            api.portal.get_registry_record(
                "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_number"
            ),
            14,
        )
        self.clean_request()

        # set outgoingmail_increment_number to False
        # => no number incrementation because irn field is editable
        api.portal.set_registry_record(
            "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_increment_number", False
        )
        reply.update()
        self.assertEquals(self.request["_hide_irn"], False)
        self.assertEquals(self.request["_auto_ref"], False)
        self.assertEquals(reply.widgets["internal_reference_no"].mode, "input")  # not hidden
        self.assertEquals(reply.widgets["internal_reference_no"].value, u"S0014")
        obj = reply.createAndAdd(self.om_params(reply))
        om = api.content.find(self.portal["outgoing-mail"], id=obj.id)[0].getObject()
        self.assertEquals(om._auto_ref, False)
        self.assertEquals(
            api.portal.get_registry_record(
                "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_number"
            ),
            14,
        )  # No increment
        self.clean_request()

        # set outgoingmail_increment_number to False and outgoingmail_edit_irn to hide
        # => number incrementation because irn field is not editable
        api.portal.set_registry_record(
            "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_edit_irn", u"hide"
        )
        reply.update()
        self.assertEquals(self.request["_hide_irn"], True)
        self.assertNotIn("_auto_ref", self.request.keys())
        self.assertEquals(reply.widgets["internal_reference_no"].mode, "hidden")
        self.assertEquals(reply.widgets["internal_reference_no"].value, u"")
        obj = reply.createAndAdd(self.om_params(reply))
        om = api.content.find(self.portal["outgoing-mail"], id=obj.id)[0].getObject()
        self.assertEquals(om.internal_reference_no, u"S0014")
        self.assertFalse(hasattr(om, "_auto_ref"))
        self.assertEquals(
            api.portal.get_registry_record(
                "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_number"
            ),
            15,
        )
        self.clean_request()

        # set outgoingmail_increment_number to False and outgoingmail_edit_irn to reply
        # => number incrementation because irn field is not editable
        api.portal.set_registry_record(
            "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_edit_irn", u"reply"
        )
        reply.update()
        self.assertEquals(self.request["_hide_irn"], False)
        self.assertEquals(self.request["_auto_ref"], False)
        self.assertEquals(reply.widgets["internal_reference_no"].mode, "input")  # not hidden
        self.assertEquals(reply.widgets["internal_reference_no"].value, u"S0015")
        obj = reply.createAndAdd(self.om_params(reply))
        om = api.content.find(self.portal["outgoing-mail"], id=obj.id)[0].getObject()
        self.assertEquals(om._auto_ref, False)
        self.assertEquals(
            api.portal.get_registry_record(
                "collective.dms.mailcontent.browser.settings.IDmsMailConfig.outgoingmail_number"
            ),
            15,
        )  # No increment
        self.clean_request()

    def test_view(self):
        self.change_user("encodeur")
        imail = sub_create(self.portal["incoming-mail"], "dmsincomingmail", datetime.now(), "my-id")
        self.assertEqual(api.content.get_state(imail), "created")
        view = IMView(imail, imail.REQUEST)
        api.portal.set_registry_record(AUC_RECORD, "mandatory")
        view.update()  # BEWARE can be called only once (plone.autoform.view.py) !
        # no treating_groups: cannot do anything
        self.assertEquals(view.widgets["ITask.assigned_user"].field.description, u"")
        # no assigned_user but mandatory
        imail.treating_groups = get_registry_organizations()[0]
        view.updateWidgets()  # because update() can be called only once
        self.assertEquals(
            view.widgets["ITask.assigned_user"].field.description,
            u"You must select an assigned user before you can propose to an agent !",
        )
        # no assigned user but mandatory only for n_plus_1 level
        api.portal.set_registry_record(AUC_RECORD, "n_plus_1")
        view.updateWidgets()
        self.assertEquals(view.widgets["ITask.assigned_user"].field.description, u"")

    def test_filter_dmsoutgoingmail_assigned_users(self):
        self.assertEqual(len(filter_dmsoutgoingmail_assigned_users(None)), 0)
        selected_orgs = get_registry_organizations()
        self.change_user("agent")
        voc = filter_dmsoutgoingmail_assigned_users(selected_orgs[0])
        self.assertListEqual([t.title for t in voc._terms], [u"Michel Chef"])  # direction generale
        voc = filter_dmsoutgoingmail_assigned_users(selected_orgs[1])
        self.assertListEqual([t.title for t in voc._terms], [u"Fred Agent", u"Jean Encodeur", u"Michel Chef"])
        self.change_user("chef")
        voc = filter_dmsoutgoingmail_assigned_users(selected_orgs[1])
        self.assertListEqual([t.title for t in voc._terms], [u"Michel Chef", u"Fred Agent", u"Jean Encodeur"])

    def test_recipients_filter_default(self):
        self.assertIsNone(recipients_filter_default(self.portal))
        # we activate contact group encoder
        api.portal.set_registry_record("imio.dms.mail.browser.settings.IImioDmsMailConfig.contact_group_encoder", True)
        self.assertIsNone(recipients_filter_default(self.portal))
        self.change_user("encodeur")
        self.assertIsNone(recipients_filter_default(self.portal))
        # we add a user in groups
        selected_orgs = get_registry_organizations()[0:2]
        api.group.add_user(groupname="{}_{}".format(selected_orgs[0], CREATING_GROUP_SUFFIX), username="chef")
        api.group.add_user(groupname="{}_{}".format(selected_orgs[1], CREATING_GROUP_SUFFIX), username="chef")
        self.assertIsNone(recipients_filter_default(self.portal))
        # we add the connected user in group
        self.add_principal_to_groups("encodeur", ["{}_{}".format(selected_orgs[1], CREATING_GROUP_SUFFIX)])
        self.assertEqual(recipients_filter_default(self.portal), u'{{"assigned_group": "{}"}}'.format(selected_orgs[1]))
        self.change_user("agent")
        self.assertIsNone(recipients_filter_default(self.portal))
        # we add the connected user in group
        self.add_principal_to_groups("agent", ["{}_{}".format(selected_orgs[1], CONTACTS_PART_SUFFIX)])
        self.assertEqual(recipients_filter_default(self.portal), u'{{"assigned_group": "{}"}}'.format(selected_orgs[1]))

    def test_OM_get_sender_email(self):
        om = get_object(oid="reponse1", ptype="dmsoutgoingmail")
        # default option is getting agent email
        self.assertEqual(om.get_sender_email(), u'"Michel Chef" <chef@macommune.be>')
        pers = om.get_sender_info()["person"]
        pers.firstname = u"Michèle"
        self.assertEqual(om.get_sender_email(), u'"Michele Chef" <chef@macommune.be>')
        # get service email
        replyto_key = "imio.dms.mail.browser.settings.IImioDmsMailConfig.omail_sender_email_default"
        api.portal.set_registry_record(replyto_key, u"service_email")
        self.assertEqual(om.get_sender_email(), u"contact@macommune.be")  # get higher email
        org = om.get_sender_info()["org"]
        org.email = u"grh@macommune.be"
        self.assertEqual(om.get_sender_email(), u"grh@macommune.be")  # get nearest email

    def test_OM_print_status(self):
        om = get_object(oid="reponse1", ptype="dmsoutgoingmail")
        om.send_modes = [u"email"]
        self.assertIsNone(om.print_status)
        self.assertFalse(om.to_be_printed())
        om.send_modes = [u"email", u"post"]
        self.assertTrue(om.to_be_printed())
        om.add_print_status()
        self.assertRegexpMatches(om.print_status, ur"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")
        self.assertFalse(om.to_be_printed())
        # dates are concatenated
        first = om.print_status
        om.add_print_status()
        self.assertTrue(om.print_status.startswith(first + u", "))
        # the markers are reindexed, or not
        om2 = get_object(oid="reponse2", ptype="dmsoutgoingmail")
        om2.add_print_status(reindex=False)
        self.assertFalse(self.portal.portal_catalog(UID=om2.UID(), markers="printed"))
        om2.add_print_status()
        self.assertTrue(self.portal.portal_catalog(UID=om2.UID(), markers="printed"))

    def test_OM_get_recipient_emails(self):
        om = get_object(oid="reponse1", ptype="dmsoutgoingmail")
        self.assertIsNone(om.orig_sender_email)
        recip1 = self.portal.unrestrictedTraverse(om.recipients[0].to_path)
        # recip1 is electrabel org
        self.assertEqual(recip1.email, u"contak@electrabel.eb")
        self.assertEqual(om.get_recipient_emails(), u"contak@electrabel.eb")
        # we add an orig_email_sender
        om.orig_sender_email = u'"Dexter Morgan" <dexter.morgan@mpd.am>'
        self.assertEqual(om.get_recipient_emails(), u'"Dexter Morgan" <dexter.morgan@mpd.am>, contak@electrabel.eb')
        om.orig_sender_email = u'"Dextèr Morgan" <dexter.morgan@mpd.am>'
        self.assertEqual(om.get_recipient_emails(), u"contak@electrabel.eb")
        # we use the same email
        om.orig_sender_email = u'"Dexter Morgan" <contak@electrabel.eb>'
        self.assertEqual(om.get_recipient_emails(), u'"Dexter Morgan" <contak@electrabel.eb>')
        # we add a recipient
        hp = self.portal["contacts"]["jeancourant"]["agent-electrabel"]
        om.recipients.append(RelationValue(self.intids.getId(hp)))
        self.assertEqual(
            om.get_recipient_emails(),
            u'"Dexter Morgan" <contak@electrabel.eb>, "Jean Courant" <jean.courant@electrabel.eb>',
        )

    def test_ImioDmsOutgoingMailWfConditionsAdapter_can_set_to_print(self):
        omail = sub_create(self.portal["outgoing-mail"], "dmsoutgoingmail", datetime.now(), "test-id")
        self.assertEqual(api.content.get_state(omail), "created")
        adapted = omail.wf_conditions()
        self.assertFalse(adapted.can_set_to_print())
        createContentInContainer(omail, "task")
        self.assertFalse(adapted.can_set_to_print())
        createContentInContainer(omail, "dmsappendixfile")
        self.assertFalse(adapted.can_set_to_print())
        createContentInContainer(omail, "dmsommainfile")
        self.assertTrue(adapted.can_set_to_print())
        # When approvings exist but are not done, cannot set to print
        with patch.object(omail, "has_approvings", side_effect=lambda all_done=False: not all_done):
            self.assertFalse(adapted.can_set_to_print())
        # When all approvings are done, can set to print
        with patch.object(omail, "has_approvings", return_value=True):
            self.assertTrue(adapted.can_set_to_print())

    def test_ImioDmsOutgoingMailWfConditionsAdapter_can_be_signed(self):
        omail = sub_create(self.portal["outgoing-mail"], "dmsoutgoingmail", datetime.now(), "test-id")
        self.assertEqual(api.content.get_state(omail), "created")
        adapted = omail.wf_conditions()
        self.assertFalse(adapted.can_be_signed())
        createContentInContainer(omail, "task")
        self.assertFalse(adapted.can_be_signed())
        createContentInContainer(omail, "dmsappendixfile")
        self.assertTrue(adapted.can_be_signed())
        filename = u"Réponse salle.odt"
        with open("%s/batchimport/toprocess/outgoing-mail/%s" % (PRODUCT_DIR, filename), "rb") as fo:
            createContentInContainer(omail, "dmsommainfile", file=NamedBlobFile(fo.read(), filename=filename))
        self.assertTrue(adapted.can_be_signed())

    def test_ImioDmsOutgoingMailWfConditionsAdapter_can_be_sent(self):
        omail = sub_create(self.portal["outgoing-mail"], "dmsoutgoingmail", datetime.now(), "test-id", title=u"test")
        self.assertEqual(api.content.get_state(omail), "created")
        adapted = omail.wf_conditions()
        # no treating_groups
        self.assertFalse(adapted.can_be_sent())
        omail.treating_groups = get_registry_organizations()[0]  # direction-generale
        # admin
        self.assertTrue(adapted.can_be_sent())
        self.change_user("chef")
        # define as email
        omail.send_modes = [u"email"]
        self.assertTrue(omail.is_email())
        self.assertFalse(adapted.can_be_sent())
        omail.email_status = u"sent at ..."
        self.assertTrue(adapted.can_be_sent())
        # also sent by post: must be printed
        omail.send_modes = [u"email", u"post"]
        self.assertFalse(adapted.can_be_sent())
        omail.print_status = u"printed at ..."
        self.assertTrue(adapted.can_be_sent())
        omail.email_status = None
        self.assertFalse(adapted.can_be_sent())
        # define as normal mail
        omail.send_modes = [u"post"]
        self.assertFalse(omail.is_email())
        self.assertTrue(adapted.can_be_sent())
        # createContentInContainer(omail, 'dmsommainfile')  # no more depend on a dmsommainfile
        # self.assertTrue(adapted.can_be_sent())

    def test_ImioDmsOutgoingMailWfConditionsAdapter_can_mark_as_signed(self):
        omail = sub_create(self.portal["outgoing-mail"], "dmsoutgoingmail", datetime.now(), "test-id", title=u"test")
        adapted = omail.wf_conditions()
        # no treating_groups
        self.assertFalse(adapted.can_mark_as_signed())
        omail.treating_groups = get_registry_organizations()[0]  # direction-generale
        # admin
        self.assertTrue(adapted.can_mark_as_signed())
        # hand signature: only an Editor
        self.change_user("lecteur")
        self.assertFalse(adapted.can_mark_as_signed())
        omail.manage_addLocalRoles("lecteur", ["Editor"])
        self.assertTrue(adapted.can_mark_as_signed())
        # electronic signature
        omail.esign = True
        self.assertFalse(adapted.can_mark_as_signed())

    def test_AssignedUserValidator(self):
        # im
        obj = get_object(oid="courrier1", ptype="dmsincomingmail")
        view = IMEdit(obj, obj.REQUEST)
        auv = AssignedUserValidator(obj, view.request, view, "fld", "widget")
        self.assertEqual(obj.treating_groups, self.pgof["direction-generale"].UID())
        obj.assigned_user = "agent1"
        # we change group: user is in
        view.request.form["form.widgets.treating_groups"] = [self.pgof["evenements"].UID()]
        self.assertIsNone(auv.validate("agent1"))
        # we change group but user is not in
        view.request.form["form.widgets.treating_groups"] = [self.pgof["direction-financiere"].UID()]
        self.assertRaises(Invalid, auv.validate, "agent1")
        # om
        obj = get_object(oid="reponse1", ptype="dmsoutgoingmail")
        view = OMEdit(obj, obj.REQUEST)
        auv = AssignedUserValidator(obj, view.request, view, "fld", "widget")
        self.assertEqual(obj.treating_groups, self.pgof["direction-generale"].UID())
        obj.assigned_user = "agent1"
        # we change group: user is in
        view.request.form["form.widgets.treating_groups"] = [self.pgof["evenements"].UID()]
        self.assertIsNone(auv.validate("agent1"))
        # we change group but user is not in
        view.request.form["form.widgets.treating_groups"] = [self.pgof["direction-financiere"].UID()]
        self.assertRaises(Invalid, auv.validate, "agent1")
        # task
        obj = get_object(oid="courrier1", ptype="dmsincomingmail")["tache1"]
        view = TaskEdit(obj, obj.REQUEST)
        auv = AssignedUserValidator(obj, view.request, view, "fld", "widget")
        self.assertEqual(obj.assigned_group, self.pgof["direction-generale"].UID())
        obj.assigned_user = "agent1"
        # we change group: user is in
        view.request.form["form.widgets.ITask.assigned_group"] = [self.pgof["evenements"].UID()]
        self.assertIsNone(auv.validate("agent1"))
        # we change group but user is not in
        view.request.form["form.widgets.ITask.assigned_group"] = [self.pgof["direction-financiere"].UID()]
        self.assertRaises(Invalid, auv.validate, "agent1")
        # we check assigned_user requirement if the imail state will be changed
        # this test is done in im wfadaptation test

    def test_invalid_sign_approve_files(self):
        """to_approve must match approval-eligibility when the mail has approvers."""
        pf = self.portal["contacts"]["personnel-folder"]
        om = sub_create(
            self.portal["outgoing-mail"],
            "dmsoutgoingmail",
            datetime.now(),
            "om-inv",
            title=u"Courrier sortant test",
            mail_type="courrier",
            treating_groups=self.pgof["direction-generale"]["grh"].UID(),
            sender=self.portal["contacts"]["jeancourant"]["agent-electrabel"].UID(),
            send_modes=u"post",
            signers=[
                {
                    "number": 1,
                    "signer": pf["dirg"]["directeur-general"].UID(),
                    "approvings": [u"_themself_"],
                    "editor": True,
                }
            ],
        )
        ct = self.portal["annexes_types"]["outgoing_dms_files"]["outgoing-dms-file"]
        with open("%s/batchimport/toprocess/outgoing-mail/Réponse salle.odt" % PRODUCT_DIR, "rb") as fo:
            f = createContentInContainer(
                om,
                "dmsommainfile",
                id="file1",
                scan_id="012999900000600",
                file=NamedBlobFile(fo.read(), filename=u"Réponse salle.odt"),
                content_category=calculate_category_id(ct),
            )
        self.assertTrue(OMApprovalAdapter(om).approvers)
        # both True / both False => valid
        f.to_sign, f.to_approve = True, True
        self.assertEqual(om.approval().invalid_sign_approve_files(), [])
        f.to_sign, f.to_approve = False, False
        self.assertEqual(om.approval().invalid_sign_approve_files(), [])
        # eligible file to_sign without to_approve => invalid
        f.to_sign, f.to_approve = True, False
        self.assertEqual(om.approval().invalid_sign_approve_files(), [f])
        # to_approve without to_sign => invalid
        f.to_sign, f.to_approve = False, True
        self.assertEqual(om.approval().invalid_sign_approve_files(), [f])
        # exempt (mailing / pdf conversion) may be to_sign without to_approve => valid
        f.to_sign, f.to_approve, f.need_mailing = True, False, True
        self.assertEqual(om.approval().invalid_sign_approve_files(), [])
        f.need_mailing = False
        f.conv_from_uid = "some-source-uid"
        self.assertEqual(om.approval().invalid_sign_approve_files(), [])
        del f.conv_from_uid
        # no approvers => never invalid (Approb. column is hidden anyway)
        om2 = sub_create(self.portal["outgoing-mail"], "dmsoutgoingmail", datetime.now(), "noappr")
        with open("%s/batchimport/toprocess/outgoing-mail/Réponse salle.odt" % PRODUCT_DIR, "rb") as fo:
            f2 = createContentInContainer(
                om2,
                "dmsommainfile",
                id="f2",
                scan_id="012999900000700",
                file=NamedBlobFile(fo.read(), filename=u"Réponse salle.odt"),
                content_category=calculate_category_id(ct),
            )
        f2.to_sign, f2.to_approve = True, False  # would be invalid if approvers existed
        self.assertFalse(OMApprovalAdapter(om2).approvers)
        self.assertEqual(om2.approval().invalid_sign_approve_files(), [])
