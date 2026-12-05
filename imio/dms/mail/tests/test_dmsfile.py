# -*- coding: utf-8 -*-
""" dmsfile.py tests for this package."""
from datetime import datetime
from imio.dms.mail.dmsfile import AddAppendixFile
from imio.dms.mail.dmsfile import AddMainFile
from imio.dms.mail.dmsfile import AppendixFileAddForm
from imio.dms.mail.dmsfile import RestrictedNamedBlobFile
from imio.dms.mail.testing import change_user
from imio.dms.mail.testing import DMSMAIL_INTEGRATION_TESTING
from imio.dms.mail.utils import sub_create
from imio.helpers.content import get_object
from plone.namedfile.file import NamedBlobFile
from plone.namedfile.utils import get_contenttype
from plone.registry.interfaces import IRegistry
from zope.component import getUtility
from zope.interface import Invalid

import imio.dms.mail as imiodmsmail
import os
import unittest


class TestDmsfile(unittest.TestCase):

    layer = DMSMAIL_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        change_user(self.portal)
        self.pc = self.portal.portal_catalog
        self.imf = self.portal["incoming-mail"]
        self.omf = self.portal["outgoing-mail"]
        self.imail = sub_create(self.imf, "dmsincomingmail", datetime.now(), "my-id")

    def test_RestrictedNamedBlobFile(self):
        path = "%s/batchimport/toprocess/outgoing-mail/Accusé de réception.odt" % imiodmsmail.__path__[0]
        odtfile = file(path, "rb")  # noqa F821
        odtblob = NamedBlobFile(data=odtfile.read(), filename=u"file.odt")
        odtfile.close()
        path = os.path.join(os.path.dirname(__file__), "files", "example.pdf")
        otherfile = file(path, "rb")  # noqa F821
        otherblob = NamedBlobFile(data=otherfile.read(), filename=u"file.pdf")
        otherfile.close()
        registry = getUtility(IRegistry)
        # check content type
        self.assertEqual(get_contenttype(odtblob), "application/vnd.oasis.opendocument.text")
        self.assertEqual(get_contenttype(otherblob), "application/pdf")
        field = RestrictedNamedBlobFile()
        # with om context and good file
        field.context = get_object(oid="reponse1", ptype="dmsoutgoingmail")["1"]
        field._validate(odtblob)
        # with bad file
        self.assertRaises(Invalid, field._validate, otherblob)
        # bad file, validation adapted
        registry["imio.dms.mail.browser.settings.IImioDmsMailConfig.omail_formats_mainfile"] = ["odt", "pdf"]
        field._validate(otherblob)

    def test_ContainerRedirectAddForm(self):
        # after adding a file via the UI, the user goes back to the mail
        omail = get_object(oid="reponse1", ptype="dmsoutgoingmail")
        for container, ptype, view_class in ((self.imail, "dmsmainfile", AddMainFile),
                                             (omail, "dmsommainfile", AddMainFile),
                                             (omail, "dmsappendixfile", AddAppendixFile)):
            view = container.restrictedTraverse("++add++{}".format(ptype))
            self.assertIsInstance(view, view_class)
            self.assertEqual(view.form_instance.portal_type, ptype)
            self.assertEqual(view.form_instance.nextURL(), container.absolute_url())

    def test_AppendixFileAddForm(self):
        # the annex form shows one title field and does not require it (DMS-1217, DMS-605)
        form = AppendixFileAddForm(self.imail, self.portal.REQUEST)
        form.update()
        self.assertNotIn("IBasic.title", form.widgets)
        self.assertEqual(form.widgets["title"].mode, "input")
        self.assertFalse(form.widgets["title"].field.required)
