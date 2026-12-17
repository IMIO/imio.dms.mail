# -*- coding: utf-8 -*-
from collective.contact.plonegroup.config import get_registry_organizations
from collective.eeafaceted.dashboard.interfaces import ICountableTab
from eea.facetednavigation.subtypes.interfaces import IFacetedNavigable
from imio.dms.mail import AUC_RECORD
from imio.dms.mail import PRODUCT_DIR
from imio.dms.mail.interfaces import IImioDmsMailLayer
from imio.dms.mail.interfaces import IPersonnelDashboard
from imio.dms.mail.setuphandlers import add_transforms
from imio.dms.mail.setuphandlers import HiddenProfiles
from imio.dms.mail.setuphandlers import list_templates
from imio.dms.mail.testing import change_user
from imio.dms.mail.testing import DMSMAIL_INTEGRATION_TESTING
from plone import api
from plone.app.portlets.interfaces import IPortletAssignmentMapping
from plone.app.testing import login
from plone.app.testing import SITE_OWNER_NAME
from plone.app.viewletmanager.interfaces import IViewletSettingsStorage
from plone.app.workflow.interfaces import ISharingPageRole
from plone.base.interfaces.constrains import ISelectableConstrainTypes
from plone.base.utils import get_installer
from plone.browserlayer.utils import registered_layers
from plone.portlets.interfaces import IPortletManager
from Products.CMFPlone.utils import safe_unicode
from zope.component import getMultiAdapter
from zope.component import getUtility
from zope.schema.interfaces import IVocabularyFactory

import unittest


class TestSetuphandlers(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        # you'll want to use this to set up anything you need for your tests
        # below
        self.portal = self.layer["portal"]
        change_user(self.portal)

    def test_postInstall(self):
        self.assertTrue(hasattr(self.portal, "incoming-mail"))
        self.assertTrue(hasattr(self.portal, "outgoing-mail"))

    def test_add_templates_order(self):
        self.assertEqual(
            [o.getId() for o in self.portal["templates"].objectValues()],
            [
                "om",
                "d-im-listing",
                "d-im-listing-tab",
                "d-im-listing-tab-details",
                "all-contacts-export",
                "export-users-groups",
                "audit-contacts",
            ],
        )
        for tup in list_templates():
            parts = tup[1].split("/")
            folder = self.portal.unrestrictedTraverse("/".join(parts[:-1]))
            self.assertEqual(folder.getObjectPosition(parts[-1]), tup[3], parts[-1])
        # subfolders are not moved: om stays first in templates, common first in om
        self.assertEqual(self.portal["templates"]["om"].getObjectPosition("common"), 10)

    def test_requests_dashboard(self):
        self.assertTrue(hasattr(self.portal, "requests"))
        req_folder = self.portal["requests"]
        self.assertTrue(ICountableTab.providedBy(req_folder))
        self.assertIn("requests-searches", req_folder)
        col_folder = req_folder["requests-searches"]
        self.assertEqual(
            [c.getId() for c in col_folder.listFolderContents()],
            [
                "all_requests",
                "to_approve",
                "to_treat",
                "in_my_group",
                "in_copy",
                "in_esign_sessions",
                "searchfor_created",
                "searchfor_to_approve",
                "searchfor_to_be_signed",
                "searchfor_signed",
                "searchfor_closed",
            ],
        )

    def test_personnel_folder_is_faceted_dashboard(self):
        pf = self.portal["contacts"]["personnel-folder"]
        # personnel-folder is the faceted dashboard
        self.assertTrue(IFacetedNavigable.providedBy(pf))
        self.assertTrue(IPersonnelDashboard.providedBy(pf))
        self.assertFalse(pf.hasProperty("default_page"))
        self.assertEqual(pf.getLayout(), "facetednavigation_view")
        self.assertEqual(list(ISelectableConstrainTypes(pf).getLocallyAllowedTypes()), ["person"])

    def test_adaptDefaultPortal(self):
        self.assertFalse(hasattr(self.portal, "news"))
        self.assertFalse(hasattr(self.portal, "events"))
        # check front-page modification
        self.assertIn("Gestion du courrier", self.portal["front-page"].Title())

    def test_setup_iconified_categories(self):
        brains = self.portal.portal_catalog.unrestrictedSearchResults(
            portal_type=["ContentCategory", "ContentSubcategory"]
        )
        self.assertTrue(brains)
        for brain in brains:
            self.assertFalse(brain._unrestrictedGetObject().predefined_title)

    def test_add_transforms(self):
        ptr = self.portal.portal_transforms
        for name in ("pdf_to_text", "pdf_to_html", "odt_to_text"):
            self.assertIn(name, ptr.objectIds())
        ptr.manage_delObjects(["odt_to_text"])
        add_transforms(self.portal)
        self.assertIn("odt_to_text", ptr.objectIds())
        # an odt document is converted to text (header, footer and images excluded)
        with open("{}/batchimport/toprocess/requests/3-degradation-voirie.odt".format(PRODUCT_DIR), "rb") as fo:
            data = ptr.convertTo("text/plain", fo.read(), mimetype="application/vnd.oasis.opendocument.text")
        self.assertTrue(safe_unicode(data.getData()).startswith("IMIO012999800000012\nAgent traitant : Michel Chef\n"))

    def test_clean_examples_step(self):
        pc = self.portal.portal_catalog
        login(self.layer["app"], SITE_OWNER_NAME)  # clean_examples needs the zope admin
        # not run outside the examples-minimal profile
        self.portal.portal_setup.runImportStepFromProfile(
            "profile-imio.dms.mail:default", "imiodmsmail-clean-examples", run_dependencies=False
        )
        self.assertEqual(len(pc(portal_type="dmsincomingmail")), 9)
        self.portal.portal_setup.runImportStepFromProfile(
            "profile-imio.dms.mail:examples-minimal", "imiodmsmail-clean-examples", run_dependencies=False
        )
        # demo mails, users and services are removed
        self.assertEqual(len(pc(portal_type=["dmsincomingmail", "dmsincoming_email"])), 0)
        self.assertListEqual([brain.id for brain in pc(portal_type="dmsoutgoingmail")], ["test_creation_modele"])
        for userid in ("encodeur", "dirg", "chef", "agent", "agent1", "lecteur", "bourgmestre"):
            self.assertIsNone(api.user.get(userid=userid), userid)
        own_org = self.portal["contacts"]["plonegroup-organization"]
        self.assertListEqual(get_registry_organizations(), [own_org["college-communal"].UID()])
        self.assertListEqual(own_org.objectIds(), ["college-communal"])
        for oid in ("electrabel", "swde", "jeancourant"):
            self.assertNotIn(oid, self.portal["contacts"])

    def test_icons(self):
        """Every icon of the package is a registry record resolving to an existing file."""
        registry = api.portal.get_tool("portal_registry")
        names = [n for n in registry.records.keys() if n.startswith("plone.icon.imio.dms.mail-")]
        names += ["plone.icon.contenttype/" + t for t in ("dmsincoming_email", "dmsoutgoing_email", "dmsommainfile")]
        self.assertEqual(len(names), 39)
        for name in names:
            self.assertIsNotNone(self.portal.unrestrictedTraverse(str(registry[name]), None), name)
        types = api.portal.get_tool("portal_types")
        self.assertEqual(types["dmsincomingmail"].icon_expr, "string:contenttype/dmsincomingmail")
        self.assertEqual(
            registry["plone.icon.contenttype/dmsincomingmail"], "++plone++imio.dms.mail/dmsincomingmail_icon.svg"
        )
        # workflow transitions use @@iconresolver records
        transitions = api.portal.get_tool("portal_workflow")["incomingmail_workflow"].transitions
        self.assertEqual(transitions["close"].actbox_icon, "%(portal_url)s/@@iconresolver/imio.dms.mail-im_close")

    def test_HiddenProfiles(self):
        self.assertListEqual(
            HiddenProfiles().getNonInstallableProfiles(), ["imio.dms.mail:singles", "imio.dms.mail:uninstall"]
        )

    def test_uninstall(self):
        login(self.portal.aq_parent, SITE_OWNER_NAME)
        installer = get_installer(self.portal, self.layer["request"])
        records = (
            AUC_RECORD,
            "imio.dms.mail.dv_clean_days",
            "collective.dms.mailcontent.browser.settings.IDmsMailConfig.signrequest_number",
            "plone.app.querystring.field.approvings.title",
            "plone.app.querystring.field.labels.title",
            "plone.bundles/imio-dms-mail.csscompilation",
            "plone.bundles/imio-dms-mail-archives.csscompilation",
            "plone.icon.contenttype/dmsincoming_email",
            "plone.icon.imio.dms.mail-im_close",
        )
        registry = api.portal.get_tool("portal_registry")
        for record in records:
            self.assertIn(record, registry.records)
        catalog = api.portal.get_tool("portal_catalog")
        sm = self.portal.getSiteManager()
        self.assertTrue(installer.uninstall_product("imio.dms.mail"))
        self.assertFalse(installer.is_product_installed("imio.dms.mail"))
        # browser layer, registry
        self.assertNotIn(IImioDmsMailLayer, registered_layers())
        for record in records:
            self.assertNotIn(record, registry.records)
        self.assertIn("plone.icon.contenttype/dmsincomingmail", registry.records)  # collective.dms.mailcontent one
        mc_prefix = "collective.dms.mailcontent.browser.settings.IDmsMailConfig."
        self.assertIn(mc_prefix + "incomingmail_number", registry.records)
        self.assertNotIn("dmsommainfile", api.portal.get_registry_record("plone.types_use_view_action_in_listings"))
        self.assertNotIn("ClassificationFolders", api.portal.get_registry_record("plone.displayed_types"))
        # actions, configlet
        actions = api.portal.get_tool("portal_actions")
        self.assertNotIn("im-listing", actions.object_portlet)
        for name in ("rename_title", "mailing"):
            self.assertNotIn(name, actions.object_buttons)
        for name in ("videos", "documentation"):
            self.assertNotIn(name, actions.user)
        self.assertNotIn(
            "imiodmsmail.settings", [a.id for a in api.portal.get_tool("portal_controlpanel").listActions()]
        )
        # catalog
        for name in (
            "approvings",
            "organization_type",
            "mail_type",
            "mail_date",
            "in_out_date",
            "state_group",
            "markers",
            "labels",
            "usages",
        ):
            self.assertNotIn(name, catalog.indexes())
        for name in ("mail_type", "in_out_date", "markers"):
            self.assertNotIn(name, catalog.schema())
        # local vocabularies, sharing roles, portlet, viewlets
        for name in (
            "collective.dms.basecontent.treating_groups",
            "collective.dms.basecontent.recipient_groups",
            "collective.task.AssignedGroups",
            "collective.task.Enquirer",
            "plone.app.vocabularies.Actions",
        ):
            self.assertIsNone(sm._utility_registrations.get((IVocabularyFactory, name)), name)
        for name in ("Base Field Writer", "DmsFile Contributor", "Treating Group Writer"):
            self.assertIsNone(sm.queryUtility(ISharingPageRole, name=name), name)
        manager = getUtility(IPortletManager, name="plone.leftcolumn")
        self.assertNotIn("portlet_dashboard", getMultiAdapter((self.portal, manager), IPortletAssignmentMapping))
        storage = getUtility(IViewletSettingsStorage)
        self.assertNotIn("plone.belowcontenttitle.keywords", storage.getHidden("plone.belowcontent", "*"))
        # kept: content types, workflows and content
        self.assertIn("dmsincoming_email", api.portal.get_tool("portal_types"))
        self.assertEqual(
            api.portal.get_tool("portal_workflow").getChainForPortalType("dmsincomingmail"), ("incomingmail_workflow",)
        )
        self.assertIn("incoming-mail", self.portal)

    def ttest_addTemplates(self):
        self.assertIn("templates", self.portal)
        self.assertEqual(len(self.portal["templates"].listFolderContents()), 2)
