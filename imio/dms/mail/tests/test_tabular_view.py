# -*- coding: utf-8 -*-
from imio.dms.mail.browser.tabular_view import TabularView
from imio.dms.mail.testing import change_user
from imio.dms.mail.testing import DMSMAIL_INTEGRATION_TESTING
from imio.helpers.content import get_object
from plone.app.contentlisting.interfaces import IContentListingObject
from zope.component import getMultiAdapter

import unittest


class TestTabularView(unittest.TestCase):
    """TabularView is the tabular_view of the collections (plone.collection behavior)."""

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        change_user(self.portal)
        self.collection = self.portal["incoming-mail"]["mail-searches"]["all_mails"]
        self.view = getMultiAdapter((self.collection, self.portal.REQUEST), name="tabular_view")
        self.pgof = self.portal["contacts"]["plonegroup-organization"]
        self.im1 = get_object(oid="courrier1", ptype="dmsincomingmail")
        self.brain = self.portal.portal_catalog(UID=self.im1.UID())[0]
        self.item = IContentListingObject(self.brain)  # as given by view.batch() in the template

    def test_from_vocabulary(self):
        voc_name = "collective.dms.basecontent.treating_groups"
        self.assertEqual(
            self.view.from_vocabulary(self.brain, self.pgof["direction-generale"].UID(), voc_name), "Direction générale"
        )
        self.assertEqual(
            self.view.from_vocabulary(
                self.brain, [self.pgof["direction-generale"].UID(), self.pgof["evenements"].UID()], voc_name
            ),
            "Direction générale<br />Événements",
        )

    def test_render_field(self):
        self.assertIsInstance(self.view, TabularView)
        self.assertEqual(
            self.view.render_field("Title", self.item),
            '<a href="{}" class="state-created">E0001 - Courrier 1</a>'.format(self.im1.absolute_url()),
        )
        self.assertEqual(self.view.render_field("review_state", self.item), "En création")
        self.assertEqual(self.view.render_field("Creator", self.item), "<span>admin</span>")
        self.assertEqual(self.view.render_field("treating_groups", self.item), "Direction générale")
        self.assertEqual(self.view.render_field("recipient_groups", self.item), "")
        self.assertEqual(
            self.view.render_field("CreationDate", self.item),
            "<span>{}</span>".format(self.view.toLocalizedTime(self.brain.CreationDate, long_format=1)),
        )
        self.assertEqual(self.view.render_field("mail_type", self.item), "courrier")
        # the page renders each field cell with render_field, dashboard columns (select_row...) are empty
        rendered = self.view()
        self.assertIn('<table class="table table-striped"', rendered)
        self.assertIn('<td class="text-nowrap" >En création</td>', rendered)
        # locked mail in the "created" search: lock icon (Bootstrap icon)
        created = [b.getObject() for b in self.portal.portal_catalog(id="searchfor_created")][0]
        view = TabularView(created, self.portal.REQUEST)
        self.im1.restrictedTraverse("lock-unlock")()
        rendered = view.render_field("Title", self.item)
        self.assertTrue(rendered.startswith("<svg "))
        self.assertIn("bi-lock", rendered)
        self.assertTrue(
            rendered.endswith(
                '</svg><a href="{}" class="state-created">E0001 - Courrier 1</a>'.format(self.im1.absolute_url())
            )
        )
