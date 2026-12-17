# -*- coding: utf-8 -*-
""" __init__.py module patches tests for this package."""
from AccessControl import getSecurityManager
from imio.dms.mail.testing import change_user
from imio.dms.mail.testing import DMSMAIL_INTEGRATION_TESTING
from imio.helpers.content import get_object
from plone import api

import unittest


class TestInit(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]

    def test_container_manage_delObjects(self):
        # an agent may call manage_delObjects on a container where he cannot delete: the items are checked
        change_user(self.portal, "agent")
        imf = self.portal["incoming-mail"]
        self.assertFalse(api.user.has_permission("Delete objects", obj=imf))
        self.assertTrue(getSecurityManager().validate(imf, imf, "manage_delObjects", imf.manage_delObjects))

    def test_dmsfile_local_roles_block(self):
        # a mail file gets the local roles of its mail
        change_user(self.portal)
        imail = get_object(oid="courrier1", ptype="dmsincomingmail")
        # a dmsmainfile is a collective.dms.basecontent DmsFile
        dfile = [obj for obj in imail.objectValues() if obj.portal_type == "dmsmainfile"][0]
        api.user.grant_roles(username="lecteur", obj=imail, roles=["Reviewer"])
        self.assertIn("Reviewer", api.user.get_roles(username="lecteur", obj=dfile))
