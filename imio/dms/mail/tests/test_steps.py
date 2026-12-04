from collective.contact.plonegroup.config import get_registry_organizations
from imio.dms.mail import DEFAULT_DISPLAYED_TABS
from imio.dms.mail import FIRST_LEVEL_TABS
from imio.dms.mail.testing import change_user
from imio.dms.mail.testing import DMSMAIL_INTEGRATION_TESTING
from imio.esign.config import get_esign_registry_enforce_signers_order
from imio.esign.config import get_esign_registry_signers_order
from imio.esign.config import set_esign_registry_enforce_signers_order
from plone import api
from z3c.relationfield.relation import RelationValue
from zope.component import getUtility
from zope.intid.interfaces import IIntIds

import unittest


class TestSteps(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        change_user(self.portal)

    def test_create_persons_from_users(self):
        pf = self.portal["contacts"]["personnel-folder"]
        self.assertListEqual(
            pf.objectIds(),
            ["personnel-searches", "chef", "agent", "lecteur", "agent1", "encodeur", "dirg", "bourgmestre"],
        )
        member = self.portal.portal_registration.addMember(id="newuser", password="TestUser=6")
        member.setMemberProperties({"fullname": "Leloup Pierre", "email": "test@macommune.be"})
        orgs = get_registry_organizations()
        api.group.add_user(groupname="%s_encodeur" % orgs[0], username="newuser")
        # with the added subscriber, the person and held_position are already added
        api.content.delete(pf["newuser"])
        self.portal.portal_setup.runImportStepFromProfile(
            "imio.dms.mail:singles", "imiodmsmail-create-persons-from-users-inverted", run_dependencies=False
        )
        # person
        self.assertListEqual(
            pf.objectIds(),
            ["personnel-searches", "chef", "agent", "lecteur", "agent1", "encodeur", "dirg", "bourgmestre", "newuser"],
        )
        nu_p = pf["newuser"]
        self.assertEqual(nu_p.firstname, "Pierre")
        self.assertEqual(nu_p.lastname, "Leloup")
        self.assertEqual(nu_p.portal_type, "person")
        # held position
        self.assertIn(orgs[0], nu_p)
        nu_hp = nu_p[orgs[0]]
        self.assertEqual(nu_hp.portal_type, "held_position")
        self.assertEqual(nu_hp.position.to_path, "/plone/contacts/plonegroup-organization/direction-generale")
        # mixed with manual content
        api.content.rename(obj=nu_p, new_id="newuser_renamed")
        api.content.rename(obj=nu_hp, new_id="%s_renamed" % orgs[0])
        api.group.add_user(groupname="%s_encodeur" % orgs[1], username="newuser")
        api.content.delete(pf["newuser_renamed"][orgs[1]])
        self.portal.portal_setup.runImportStepFromProfile(
            "imio.dms.mail:singles", "imiodmsmail-create-persons-from-users-inverted", run_dependencies=False
        )
        self.assertListEqual(
            pf.objectIds(),
            ["personnel-searches", "chef", "agent", "lecteur", "agent1", "encodeur", "dirg", "bourgmestre",
             "newuser_renamed"],
        )
        self.assertListEqual(nu_p.objectIds(), ["%s_renamed" % orgs[0], orgs[1]])

    def test_configure_demo_esign_signers_order(self):
        pf = self.portal["contacts"]["personnel-folder"]
        self.portal.portal_setup.runImportStepFromProfile(
            "imio.dms.mail:singles", "imiodmsmail-activate-om-signing", run_dependencies=False
        )
        self.assertTrue(get_esign_registry_enforce_signers_order())
        self.assertEqual(
            list(get_esign_registry_signers_order()),
            [pf["bourgmestre"]["bourgmestre"].UID(), pf["dirg"]["directeur-general"].UID()],
        )
        # rerun: a new signer is appended, a manual unchecking is kept
        set_esign_registry_enforce_signers_order(False)
        college = self.portal["contacts"]["plonegroup-organization"]["college-communal"]
        pf["agent"].invokeFactory(
            "held_position", "college", position=RelationValue(getUtility(IIntIds).getId(college)), usages=["signer"]
        )
        self.portal.portal_setup.runImportStepFromProfile(
            "imio.dms.mail:singles", "imiodmsmail-activate-om-signing", run_dependencies=False
        )
        self.assertFalse(get_esign_registry_enforce_signers_order())
        self.assertEqual(
            list(get_esign_registry_signers_order()),
            [pf["bourgmestre"]["bourgmestre"].UID(), pf["dirg"]["directeur-general"].UID(),
             pf["agent"]["college"].UID()],
        )

    def test_light_mode(self):
        def run(step):
            self.portal.portal_setup.runImportStepFromProfile("imio.dms.mail:singles", step, run_dependencies=False)

        run("imiodmsmail-activate-light-mode")
        self.assertListEqual(api.portal.get_registry_record("imio.dms.mail.displayed_tabs"), ["requests"])
        self.assertFalse(self.portal["requests"].exclude_from_nav())
        self.assertTrue(self.portal["incoming-mail"].exclude_from_nav())
        self.assertTrue(self.portal["plus"].exclude_from_nav())
        run("imiodmsmail-deactivate-light-mode")
        self.assertListEqual(
            api.portal.get_registry_record("imio.dms.mail.displayed_tabs"),
            [tab for tab in FIRST_LEVEL_TABS if tab in DEFAULT_DISPLAYED_TABS + ["requests"]],
        )
        self.assertFalse(self.portal["requests"].exclude_from_nav())
        self.assertFalse(self.portal["incoming-mail"].exclude_from_nav())
        self.assertFalse(self.portal["plus"].exclude_from_nav())
