# -*- coding: utf-8 -*-
from Acquisition import aq_parent
from collections import OrderedDict
from collective.contact.core.browser.address import get_address
from collective.contact.widget.interfaces import IContactContent
from collective.dms.basecontent.browser.viewlets import VersionsViewlet
from collective.eeafaceted.batchactions.browser.viewlets import BatchActionsViewlet
from collective.eeafaceted.collectionwidget.interfaces import NotDashboardContextException
from collective.eeafaceted.collectionwidget.utils import getCurrentCollection
from collective.iconifiedcategory.interfaces import ICategorizedApproved
from collective.iconifiedcategory.interfaces import ICategorizedSigned
from collective.messagesviewlet.browser.messagesviewlet import GlobalMessagesViewlet
from collective.messagesviewlet.message import generate_uid
from collective.messagesviewlet.message import PseudoMessage
from collective.task.browser.viewlets import TaskParentViewlet
from imio.annex.content.annex import IAnnex
from imio.dms.mail import _tr as _
from imio.dms.mail.browser.table import IMVersionsTable
from imio.dms.mail.browser.table import OMVersionsTable
from imio.dms.mail.browser.table import SignRequestVersionsTable
from imio.dms.mail.browser.views import ImioSessionsListingView
from imio.dms.mail.dmsmail import IImioDmsOutgoingMail
from imio.dms.mail.utils import acroform_errors
from imio.dms.mail.utils import is_esign
from imio.esign.browser.views import AcroformErrorsViewlet
from imio.esign.browser.views import BaseSignersOrderViewlet
from imio.esign.browser.views import FacetedSessionInfoViewlet
from imio.esign.browser.views import ItemSessionInfoViewlet
from imio.helpers.content import richtextval
from imio.helpers.xhtml import object_link
from imio.prettylink.interfaces import IPrettyLink
from plone import api
from plone.app.layout.viewlets import ViewletBase
from plone.app.layout.viewlets.common import FooterViewlet
from Products.CMFPlone.utils import safe_unicode
from Products.Five.browser.pagetemplatefile import ViewPageTemplateFile
from zc.relation.interfaces import ICatalog
from zope.cachedescriptors.property import CachedProperty
from zope.component import getUtility
from zope.i18n import translate
from zope.interface import alsoProvides
from zope.intid.interfaces import IIntIds


class ContactContentBackrefsViewlet(ViewletBase):
    # def update(self):
    #    super(ContactContentBackrefsViewlet, self).update()

    def backrefs(self):
        # indirection method added to be easier overrided
        return sorted(self.find_relations(), key=lambda brain: brain.created, reverse=True)

    def find_relations(self, from_attribute=None, from_interfaces_flattened=None):
        """
        Parameters:
        - from_attribute: schema attribute string
        - from_interfaces_flattened: Interface class (only one)
        """
        ret = []
        catalog = getUtility(ICatalog)
        intids = getUtility(IIntIds)
        query = {"to_id": intids.getId(self.context)}
        if from_attribute is not None:
            query["from_attribute"] = from_attribute
        if from_interfaces_flattened is not None:
            query["from_interfaces_flattened"] = from_interfaces_flattened
        for relation in catalog.findRelations(query):
            # we skip relations between contacts (already shown)
            # nevertheless what about heldposition references for a person: subquery ?
            if IContactContent.providedBy(relation.from_object):
                continue
            # PERF TEST TODO: use directly objects or use the path as request in the portal_catalog to find brain
            ret.append(relation.from_path)
        all_obj = api.portal.get_registry_record(
            "imio.dms.mail.browser.settings.IImioDmsMailConfig.all_backrefs_view", default=False
        )
        pc = api.portal.get_tool("portal_catalog")
        method = all_obj and pc.unrestrictedSearchResults or pc.searchResults
        return method(path={"query": ret, "depth": 0})

    index = ViewPageTemplateFile("templates/contactcontent_backrefs.pt")

    def render(self):
        if not self.request.get("ajax_load", False):
            return self.index()
        return ""


class DMSTaskParentViewlet(TaskParentViewlet):

    display_above_element = False


class IMVersionsViewlet(VersionsViewlet):

    portal_type = "dmsmainfile"
    __table__ = IMVersionsTable


class OMVersionsViewlet(VersionsViewlet):

    portal_type = "dmsommainfile"
    __table__ = OMVersionsTable


class SignRequestVersionsViewlet(VersionsViewlet):

    portal_type = "dmsappendixfile"
    __table__ = SignRequestVersionsTable

    def _prepare_table_render(self):
        # a signing request has no print flow, but files can be signed and approved
        alsoProvides(self.table, ICategorizedSigned)
        alsoProvides(self.table, ICategorizedApproved)


class PrettyLinkTitleViewlet(ViewletBase):
    """
    Viewlet displaying a pretty link title
    """

    def adapted(self, showColors=False, display_tag_title=False, isViewable=False):
        plo = IPrettyLink(self.context)
        plo.showContentIcon = True
        plo.showColors = showColors
        plo.display_tag_title = display_tag_title
        plo.isViewable = isViewable
        plo.notViewableHelpMessage = ""
        return plo


class ContextInformationViewlet(GlobalMessagesViewlet):
    """
    Viewlet displaying context information
    """

    def getAllMessages(self):
        """Warn about incomplete recipient addresses and invalid sign/approve combinations."""
        ret = []
        # invalid to_sign/to_approve combination on an outgoing mail or a sign request with approvers
        if self.context.portal_type in ("dmsoutgoingmail", "sign_request"):
            approval = self.context.approval()
            invalid_files = approval.invalid_sign_approve_files() if approval.is_state_before_approve() else []
            for afile in invalid_files:
                msg = _(u"The file '${title}' has an invalid signature/approval combination: a file to be signed must "
                        u"also be approved, and vice versa.", mapping={"title": safe_unicode(afile.Title())})
                ret.append(
                    PseudoMessage(msg_type="significant", text=richtextval(msg),
                                  hidden_uid=generate_uid(), can_hide=False)
                )
        # incomplete recipient/contact address fields
        if IContactContent.providedBy(self.context):
            contacts = [self.context]
        elif IImioDmsOutgoingMail.providedBy(self.context):
            contacts = []
            for rv in self.context.recipients or []:
                if not rv.isBroken() and rv.to_path:
                    contacts.append(self.context.restrictedTraverse(rv.to_path))
        else:
            contacts = []
        errors = []
        for contact in contacts:
            address = get_address(contact)
            empty_keys = []
            for key in (
                "street",
                "number",
                "zip_code",
                "city",
            ):
                if not address.get(key, ""):
                    empty_keys.append(translate(key, domain="imio.dms.mail", context=self.request))
            if empty_keys:
                errors.append((contact, empty_keys))

        for (contact, keys) in errors:
            msg = translate(
                u"This contact '${title}' has missing address fields: ${keys}",
                domain="imio.dms.mail",
                context=self.request,
                mapping={
                    "title": object_link(contact, view="edit", attribute="get_full_title"),
                    "keys": ", ".join(keys),
                },
            )
            ret.append(
                PseudoMessage(msg_type="significant", text=richtextval(msg), hidden_uid=generate_uid(), can_hide=False)
            )
        return ret

    def render(self):
        # Wrap in an always-present container so the banner can be AJAX-refreshed
        # (via jQuery .load) even when there is currently no message.
        return u'<div id="dms-context-messages">{0}</div>'.format(
            super(ContextInformationViewlet, self).render()
        )


class CKBatchActionsViewlet(BatchActionsViewlet):
    """Made this specific viewlet only available on right view."""

    def available(self):
        """Global availability of the viewlet."""
        return self.view.__name__ == "ck-templates-listing"


class ImioFooterViewlet(FooterViewlet):
    def update(self):
        super(FooterViewlet, self).update()
        self.version = api.portal.get_registry_record("imio.dms.mail.product_version", default="3.0") or "unknown"
        self.dashversion = self.version.replace(".", "-")


class ImioFacetedSessionInfoViewlet(FacetedSessionInfoViewlet):
    sessions_listing_view = ImioSessionsListingView

    @property
    def sessions_collection_uid(self):
        return "__not_needed__"

    @property
    def _esign_collection(self):
        """The currently selected collection if it is an "in_esign_sessions" one."""
        try:
            collection = getCurrentCollection(self.context)
        except NotDashboardContextException:
            return None
        if collection is not None and collection.getId() == "in_esign_sessions":
            return collection
        return None

    def available(self):
        return self._esign_collection is not None

    def render(self):
        collection = self._esign_collection
        if collection is None:
            return ""
        if self.sessions:
            return self.index()
        self.request.set("esign_portal_type",
                         collection.aq_parent.aq_parent.getId() == "requests" and "sign_request" or "dmsoutgoingmail")
        return self.sessions_listing_view(self.context, self.request).render_table()


class ImioItemSessionInfoViewlet(ItemSessionInfoViewlet):

    def get_table_rows(self, column):
        """Get the table rows following the column"""
        return {1: ["session_id", "state"],
                2: ["external_link", "update_date"]}.get(column, [])

    @property
    def session_listing_url(self):
        return api.portal.get().absolute_url() + "/@@parapheo"

    def collapsible_css_default(self):
        return "collapsible discreet active"

    def collapsible_content_css_default(self):
        return "collapsible-content discreet"


class CollaboraFieldShadingsViewlet(ViewletBase):
    """Enable Writer field shadings by default in the Collabora editor."""

    # Sends the .uno:Marks toggle once the Collabora document is loaded, so Writer
    # field shadings (grey background on mail-merge fields, like desktop
    # LibreOffice) are on by default. The toggle has no persistent
    # LibreOffice-profile default, so it is re-sent each editing session. It reads
    # the iframe at message time, so rendering in <head> is fine.
    COLLABORA_FIELD_SHADINGS_SCRIPT = u"""\
    <script type="text/javascript">
    (function () {
    window.addEventListener("message", function (e) {
        var msg;
        try { msg = JSON.parse(e.data); } catch (err) { return; }
        if (!msg || !msg.Values || msg.Values.Status !== "Document_Loaded") { return; }
        var iframe = document.getElementById("cool-iframe");
        if (!iframe || !iframe.contentWindow) { return; }
        iframe.contentWindow.postMessage(JSON.stringify({
        MessageId: "Send_UNO_Command",
        Values: { Command: ".uno:Marks" }
        }), iframe.getAttribute("collabora_server_url"));
    }, false);
    })();
    </script>
    """

    def render(self):
        return self.COLLABORA_FIELD_SHADINGS_SCRIPT


class PersonnelSignersOrderViewlet(BaseSignersOrderViewlet):
    """On the personnel dashboard: all the signers."""

    def get_signer_ids(self):
        return None


class ImioAcroformErrorsViewlet(AcroformErrorsViewlet):
    """Before signing, the files to sign are checked against the signers and seal of their container,
    from then on against their session."""

    session_info_viewlet_class = ImioItemSessionInfoViewlet

    @CachedProperty
    def errors(self):
        """Return OrderedDict {file uid: (file object, [translated error messages])}."""
        container = aq_parent(self.context) if IAnnex.providedBy(self.context) else self.context
        # only an outgoing mail or a sign request can be signed electronically, without it no session to check
        if not is_esign(container):
            return OrderedDict()
        if not container.approval().is_state_before_or_approve():
            return super(ImioAcroformErrorsViewlet, self).errors
        uid = self.context.UID()
        return OrderedDict(
            [(fobj.UID(), (fobj, [translate(msg, context=self.request) for msg in messages]))
             for fobj, messages in acroform_errors(container, stored=True) if uid in (container.UID(), fobj.UID())]
        )

    def file_url(self, obj):
        """No link: the viewlet is mostly displayed on the mail, where the file title is enough."""
        return None
