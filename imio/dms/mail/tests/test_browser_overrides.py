# -*- coding: utf-8 -*-
"""Test browser overrides."""
from collective.eeafaceted.dashboard.browser.facetedcollectionportlet import Assignment
from imio.dms.mail.browser.overrides import ClassificationJSONCollectionsCount
from imio.dms.mail.browser.overrides import DocsGroupsOverviewControlPanel
from imio.dms.mail.browser.overrides import DocsUsersOverviewControlPanel
from imio.dms.mail.browser.overrides import DocumentBylineViewlet
from imio.dms.mail.browser.overrides import FacetedCollectionPortletRenderer
from imio.dms.mail.browser.overrides import IMRenderCategoryView
from imio.dms.mail.browser.overrides import LockInfoViewlet
from imio.dms.mail.browser.overrides import LockingOperations
from imio.dms.mail.browser.overrides import Plone
from imio.dms.mail.testing import change_user
from imio.dms.mail.testing import DMSMAIL_INTEGRATION_TESTING
from imio.dms.mail.tests.test_viewlets import get_viewlet
from imio.helpers.content import get_object
from OFS.LockItem import LockItem
from plone import api
from plone.app.testing import login
from plone.browserlayer.utils import registered_layers
from plone.portlets.interfaces import IPortletManager
from plone.portlets.interfaces import IPortletRenderer
from Products.CMFPlone.utils import safe_unicode
from Products.Five import BrowserView
from zope.annotation import IAnnotations
from zope.component import getMultiAdapter
from zope.component import getUtility
from zope.interface import alsoProvides
from zope.interface.interfaces import ComponentLookupError

import json
import unittest


class TestIMRenderCategoryView(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        change_user(self.portal)

    def render(self, path):
        view = self.portal.unrestrictedTraverse(path).unrestrictedTraverse("@@render_collection_widget_category")
        self.assertIsInstance(view, IMRenderCategoryView)
        return view(widget=None)

    def test_contact_infos(self):
        view = IMRenderCategoryView(self.portal["contacts"]["orgs-searches"], self.portal.REQUEST)
        infos = view.contact_infos()
        self.assertListEqual(
            sorted(infos.keys()), ["cls-searches", "hps-searches", "orgs-searches", "persons-searches"]
        )
        self.assertListEqual(
            [infos[key]["icon"] for key in ("orgs-searches", "hps-searches", "persons-searches", "cls-searches")],
            ["contenttype/organization", "person-fill-add", "contenttype/person", "contenttype/directory"],
        )

    def test__get_category_template(self):
        icons = self.portal.restrictedTraverse("@@iconresolver")
        # incoming mail dashboard: add icons for mail and email
        rendered = self.render("incoming-mail/mail-searches")
        self.assertIn('href="http://nohost/plone/incoming-mail/++add++dmsincomingmail?no_redirect=1"', rendered)
        self.assertIn('href="http://nohost/plone/incoming-mail/++add++dmsincoming_email?no_redirect=1"', rendered)
        self.assertIn(icons.tag("contenttype/dmsincomingmail"), rendered)
        self.assertIn(icons.tag("contenttype/dmsincoming_email"), rendered)
        # outgoing mail dashboard
        rendered = self.render("outgoing-mail/mail-searches")
        self.assertIn('href="http://nohost/plone/outgoing-mail/++add++dmsoutgoingmail?no_redirect=1"', rendered)
        self.assertIn(icons.tag("contenttype/dmsoutgoingmail"), rendered)
        # signing requests dashboard
        rendered = self.render("requests/requests-searches")
        self.assertIn('href="http://nohost/plone/requests/++add++sign_request?no_redirect=1"', rendered)
        self.assertIn(icons.tag("contenttype/sign_request"), rendered)
        # classification folders dashboard
        rendered = self.render("folders/folder-searches")
        self.assertIn('href="http://nohost/plone/folders/++add++ClassificationFolder?no_redirect=1"', rendered)
        self.assertIn('href="http://nohost/plone/folders/@@import?no_redirect=1"', rendered)
        self.assertIn(icons.tag("contenttype/classificationfolder"), rendered)
        self.assertIn(icons.tag("upload"), rendered)
        # contacts dashboards: contact type icons and modals
        rendered = self.render("contacts/orgs-searches")
        self.assertIn('href="http://nohost/plone/contacts/++add++organization"', rendered)
        self.assertIn('class="pat-plone-modal"', rendered)
        self.assertIn(icons.tag("contenttype/organization"), rendered)
        rendered = self.render("contacts/hps-searches")
        self.assertIn('href="http://nohost/plone/contacts/@@add-contact"', rendered)
        self.assertIn(icons.tag("person-fill-add"), rendered)
        rendered = self.render("contacts/persons-searches")
        self.assertIn(icons.tag("contenttype/person"), rendered)
        rendered = self.render("contacts/cls-searches")
        self.assertIn('href="http://nohost/plone/contacts/contact-lists-folder"', rendered)
        self.assertIn(icons.tag("contenttype/directory"), rendered)
        self.assertNotIn('class="pat-plone-modal"', rendered)
        # other dashboard: only the category title
        rendered = self.render("tasks/task-searches")
        self.assertNotIn("portlet_add_icons", rendered)
        self.assertIn('<div class="title">', rendered)
        # a reader has no add icon
        change_user(self.portal, "lecteur")
        IAnnotations(self.portal.REQUEST).pop("plone.memoize")  # plone_portal_state member is memoized
        rendered = self.render("incoming-mail/mail-searches")
        self.assertNotIn("++add++dmsincomingmail", rendered)


class TestDocumentBylineViewlet(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        change_user(self.portal)
        self.im1 = get_object(oid="courrier1", ptype="dmsincomingmail")
        self.om1 = get_object(oid="reponse1", ptype="dmsoutgoingmail")

    def test_show(self):
        viewlet = get_viewlet(self.im1, "imio.history.documentbyline", "plone.belowcontenttitle")
        self.assertIsInstance(viewlet, DocumentBylineViewlet)
        self.assertTrue(viewlet.show())
        msf = self.portal["incoming-mail"]["mail-searches"]
        self.assertFalse(get_viewlet(msf, "imio.history.documentbyline", "plone.belowcontenttitle").show())

    def test_show_about(self):
        # no creators on incoming mails
        viewlet = get_viewlet(self.im1, "imio.history.documentbyline", "plone.belowcontenttitle")
        self.assertFalse(viewlet.show_about())
        self.assertNotIn("label-by-author", viewlet.render())
        viewlet = get_viewlet(self.om1, "imio.history.documentbyline", "plone.belowcontenttitle")
        self.assertTrue(viewlet.show_about())
        self.assertIn("label-by-author", viewlet.render())


class TestLockInfoViewlet(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        change_user(self.portal)

    def test_lock_is_stealable(self):
        omf = get_object(oid="reponse1", ptype="dmsoutgoingmail")["1"]
        # webdav lock, as set by zopeedit (not a plone.locking stealable lock)
        lock = LockItem(api.user.get_current().getUser())
        omf.wl_setLock(lock.getLockToken(), lock)
        viewlet = get_viewlet(omf, "plone.lockinfo", "plone.abovecontent")
        self.assertIsInstance(viewlet, LockInfoViewlet)
        # external editor enabled type: always stealable
        self.assertTrue(viewlet.lock_is_stealable())
        api.portal.set_registry_record("externaleditor.externaleditor_enabled_types", [])
        viewlet = LockInfoViewlet(omf, self.portal.REQUEST, None, None)
        self.assertFalse(viewlet.lock_is_stealable())


class TestLockingOperations(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        change_user(self.portal)

    def test_force_unlock(self):
        omf = get_object(oid="reponse1", ptype="dmsoutgoingmail")["1"]
        omf.restrictedTraverse("lock-unlock")()
        self.assertTrue(omf.wl_isLocked())
        view = omf.restrictedTraverse("@@plone_lock_operations")
        self.assertIsInstance(view, LockingOperations)
        view.force_unlock()
        self.assertFalse(omf.wl_isLocked())
        self.assertEqual(self.portal.REQUEST.response.getHeader("Location"), "{}/view".format(omf.absolute_url()))


class TestPloneView(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]

    def test_showToolbar(self):
        # content views and actions menu (Plone 4 editable border), even for an editor
        change_user(self.portal)
        view = get_object(oid="courrier1", ptype="dmsincomingmail").unrestrictedTraverse("@@plone")
        self.assertIsInstance(view, Plone)
        self.assertEqual(view.showToolbar(), False)
        view = self.portal["front-page"].unrestrictedTraverse("@@plone")
        self.assertEqual(view.showToolbar(), True)


class TestPhysicalNavigationBreadcrumbs(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        self.request = self.portal.REQUEST
        for layer in registered_layers():
            alsoProvides(self.request, layer)
        change_user(self.portal)

    def test_breadcrumbs(self):
        im1 = get_object(oid="courrier1", ptype="dmsincomingmail")
        crumbs = getMultiAdapter((im1["tache1"], self.request), name="breadcrumbs_view").breadcrumbs()
        # the hidden period folder isn't displayed but the urls are right
        self.assertListEqual(
            [(safe_unicode(dic["Title"]), dic["absolute_url"]) for dic in crumbs],
            [
                ("Entrant", "http://nohost/plone/incoming-mail"),
                ("E0001 - Courrier 1", im1.absolute_url()),
                ("Tâche 1", im1["tache1"].absolute_url()),
            ],
        )


class TestIDMUtilsMethods(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def test_outgoingmail_folder(self):
        portal = self.layer["portal"]
        view = portal.unrestrictedTraverse("@@cdmc-utils")
        self.assertEqual(view.outgoingmail_folder(), portal["outgoing-mail"])


class TestBaseOverviewControlPanel(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        self.request = self.portal.REQUEST

    def test_portal_roles(self):
        users = DocsUsersOverviewControlPanel(self.portal, self.request)
        self.assertListEqual(users.portal_roles, ["Batch importer", "Manager", "Member", "Site Administrator"])
        groups = DocsGroupsOverviewControlPanel(self.portal, self.request)
        self.assertListEqual(groups.portal_roles, ["Manager", "Member", "Site Administrator"])

    def test_doSearch(self):
        # site administrator: roles cannot be assigned, users cannot be deleted
        change_user(self.portal)
        view = DocsUsersOverviewControlPanel(self.portal, self.request)
        results = view.doSearch("agent")
        self.assertListEqual(sorted([res["userid"] for res in results]), ["agent", "agent1"])
        for res in results:
            self.assertFalse(res["can_delete"])
            self.assertFalse(any([dic["canAssign"] for dic in res["roles"].values()]))
        view = DocsGroupsOverviewControlPanel(self.portal, self.request)
        results = view.doSearch("Administrators")
        self.assertIn("Administrators", [res["groupid"] for res in results])
        for res in results:
            self.assertFalse(any([dic["canAssign"] for dic in res["roles"].values()]))
        # zope admin: unchanged
        login(self.layer["app"], "admin")
        view = DocsUsersOverviewControlPanel(self.portal, self.request)
        results = view.doSearch("agent")
        self.assertTrue(all([res["roles"]["Member"]["canAssign"] for res in results]))


class TestFacetedCollectionPortletRenderer(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        change_user(self.portal)

    def test__criteriaHolder(self):
        msf = self.portal["incoming-mail"]["mail-searches"]
        request = self.portal.REQUEST
        for layer in registered_layers():
            alsoProvides(request, layer)
        manager = getUtility(IPortletManager, name="plone.leftcolumn")
        renderer = getMultiAdapter((msf, request, BrowserView(msf, request), manager, Assignment()), IPortletRenderer)
        self.assertIsInstance(renderer, FacetedCollectionPortletRenderer)
        renderer = FacetedCollectionPortletRenderer(msf, self.portal.REQUEST, None, None, None)
        self.assertEqual(renderer._criteriaHolder, msf)
        im1 = get_object(oid="courrier1", ptype="dmsincomingmail")
        renderer = FacetedCollectionPortletRenderer(im1, self.portal.REQUEST, None, None, None)
        self.assertEqual(renderer._criteriaHolder, self.portal["incoming-mail"])
        renderer = FacetedCollectionPortletRenderer(self.portal["front-page"], self.portal.REQUEST, None, None, None)
        self.assertIsNone(renderer._criteriaHolder)


class TestClassificationJSONCollectionsCount(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        change_user(self.portal)

    def test_get_context(self):
        request = self.portal.REQUEST
        for layer in registered_layers():
            alsoProvides(request, layer)
        cf = self.portal.portal_catalog(portal_type="ClassificationFolder")[0].getObject()
        view = getMultiAdapter((cf, request), name="json_collections_count")
        self.assertIsInstance(view, ClassificationJSONCollectionsCount)
        self.assertEqual(view.get_context(cf), self.portal["folders"])
        view = ClassificationJSONCollectionsCount(self.portal["folders"], self.portal.REQUEST)
        self.assertEqual(view.get_context(self.portal["folders"]), self.portal["folders"])
        self.assertEqual(view.get_context(self.portal["front-page"]), self.portal)
        res = json.loads(view())
        self.assertIn("countByCollection", res)


class TestOverridesZcml(unittest.TestCase):
    """Registrations removed by browser/overrides.zcml."""

    layer = DMSMAIL_INTEGRATION_TESTING

    def test_unconfigure(self):
        portal = self.layer["portal"]
        change_user(portal)
        im1 = get_object(oid="courrier1", ptype="dmsincomingmail")
        self.assertRaises(
            ComponentLookupError, get_viewlet, im1, "iconifiedcategory.childs", "plone.belowcontentbody"
        )
