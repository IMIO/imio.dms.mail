# -*- coding: utf-8 -*-
"""Subscribers."""
from Acquisition import aq_get  # noqa
from Acquisition import aq_parent
from collective.behavior.talcondition.utils import _evaluateExpression
from collective.classification.folder.content.vocabularies import set_folders_tree
from collective.contact.core.interfaces import IContactCoreParameters
from collective.contact.plonegroup.browser.settings import IContactPlonegroupConfig
from collective.contact.plonegroup.config import get_registry_functions
from collective.contact.plonegroup.config import get_registry_organizations
from collective.contact.plonegroup.interfaces import INotPloneGroupContact
from collective.contact.plonegroup.interfaces import IPloneGroupContact
from collective.contact.plonegroup.utils import get_own_organization_path
from collective.contact.plonegroup.utils import organizations_with_suffixes
from collective.dms.basecontent.dmsfile import IDmsFile
from collective.dms.scanbehavior.behaviors.behaviors import IScanFields
from collective.documentgenerator.utils import get_site_root_relative_path
from collective.documentviewer.subscribers import handle_file_creation
from collective.iconifiedcategory.content.events import categorized_content_created
from collective.iconifiedcategory.interfaces import IIconifiedPrintable
from collective.iconifiedcategory.utils import get_category_object
from collective.iconifiedcategory.utils import update_categorized_elements
from collective.querynextprev.interfaces import INextPrevNotNavigable
from collective.task.interfaces import ITaskContainerMethods
from collective.wfadaptations.api import get_applied_adaptations
from DateTime import DateTime
from imio.dms.mail import _
from imio.dms.mail import ALL_SERVICE_FUNCTIONS
from imio.dms.mail import ARCHIVE_SITE
from imio.dms.mail import CREATING_GROUP_SUFFIX
from imio.dms.mail import DV_AVOIDED_TYPES
from imio.dms.mail import GE_CONFIG
from imio.dms.mail import GENERATED_SIGNING_KEY
from imio.dms.mail import get_empty_signers_value
from imio.dms.mail import IM_EDITOR_SERVICE_FUNCTIONS
from imio.dms.mail import IM_READER_SERVICE_FUNCTIONS
from imio.dms.mail.adapters import OMApprovalAdapter
from imio.dms.mail.adapters import SignRequestApprovalAdapter
# from imio.dms.mail import MAIN_FOLDERS
from imio.dms.mail.browser.settings import default_creating_group
from imio.dms.mail.browser.settings import IImioDmsMailConfig
from imio.dms.mail.content.behaviors import check_signing_combination
from imio.dms.mail.content.behaviors import ISigningBehavior
from imio.dms.mail.content.behaviors import ISignRequestSigningBehavior
from imio.dms.mail.interfaces import IActionsPanelFolderOnlyAdd
from imio.dms.mail.interfaces import IPersonnelContact
from imio.dms.mail.interfaces import IProtectedItem
from imio.dms.mail.overrides import COLLABORA_CALLBACK
from imio.dms.mail.setuphandlers import blacklistPortletCategory
from imio.dms.mail.utils import acroform_errors
from imio.dms.mail.utils import create_personnel_content
from imio.dms.mail.utils import create_read_label_cron_task
from imio.dms.mail.utils import eml_preview
from imio.dms.mail.utils import ensure_set_field
from imio.dms.mail.utils import get_allowed_content_types
from imio.dms.mail.utils import get_dms_config
from imio.dms.mail.utils import has_real_signers
from imio.dms.mail.utils import has_signing_values
from imio.dms.mail.utils import invalidate_users_groups
from imio.dms.mail.utils import is_esign
from imio.dms.mail.utils import is_hp_used_in_signer_rules
from imio.dms.mail.utils import is_in_user_groups
from imio.dms.mail.utils import update_approvers_settings
from imio.dms.mail.utils import update_transitions_auc_config
from imio.dms.mail.utils import update_transitions_levels_config
from imio.esign.audit import audit as esign_audit
from imio.esign.browser.views import ExternalSessionCreateView
from imio.esign.config import get_esign_registry_seal_code
from imio.esign.config import get_esign_registry_seal_email
from imio.esign.config import update_esign_registry_signers_order
from imio.esign.events import on_annex_added
from imio.esign.events import on_annex_modified
from imio.esign.events import on_annex_to_sign_changed
from imio.esign.utils import get_session_annotation
from imio.esign.utils import remove_files_from_session
from imio.helpers.cache import invalidate_cachekey_volatile_for
from imio.helpers.cache import setup_ram_cache
from imio.helpers.content import uuidToObject
from imio.helpers.security import check_zope_admin
from imio.helpers.security import get_environment
from imio.helpers.security import get_zope_root
from imio.helpers.security import set_site_from_package_config
from imio.pm.wsclient.browser.settings import notify_configuration_changed
from OFS.interfaces import IObjectWillBeRemovedEvent
from operator import itemgetter
from plone import api
from plone.app.controlpanel.interfaces import IConfigurationChangedEvent
from plone.app.linkintegrity.handlers import referencedObjectRemoved
from plone.app.linkintegrity.interfaces import ILinkIntegrityInfo
from plone.app.users.browser.personalpreferences import UserDataConfiglet
from plone.dexterity.interfaces import IDexterityFTI
from plone.namedfile.utils import get_contenttype
from plone.registry.interfaces import IRecordModifiedEvent
from plone.registry.interfaces import IRegistry
from Products.CMFCore.utils import getToolByName
from Products.CMFPlone.interfaces import IHideFromBreadcrumbs
from Products.CMFPlone.utils import base_hasattr
from Products.CMFPlone.utils import safe_unicode
from z3c.relationfield.event import removeRelations as orig_removeRelations
from z3c.relationfield.event import updateRelations as orig_updateRelations
from z3c.relationfield.relation import RelationValue
from zc.relation.interfaces import ICatalog  # noqa
from zExceptions import Redirect
# from zope.component.interfaces import ComponentLookupError
from zope.annotation import IAnnotations
from zope.component import getAdapter
from zope.component import getMultiAdapter
from zope.component import getSiteManager
from zope.component import getUtility
from zope.component import queryUtility
from zope.container.interfaces import IContainerModifiedEvent
from zope.globalrequest import getRequest
from zope.i18n import translate
from zope.interface import alsoProvides
from zope.interface import Invalid
from zope.interface import noLongerProvides
from zope.intid.interfaces import IIntIds
from zope.lifecycleevent import Attributes
from zope.lifecycleevent import modified
from zope.lifecycleevent import ObjectModifiedEvent
from zope.lifecycleevent.interfaces import IObjectRemovedEvent
from zope.ramcache.interfaces.ram import IRAMCache

import datetime
import logging
import os
import transaction
import zope.event


try:
    from imio.helpers.ram import imio_global_cache
    from imio.helpers.ram import IMIORAMCache
except ImportError:
    imio_global_cache = None

try:
    from plone.app.referenceablebehavior.referenceable import IReferenceable
except ImportError:
    from zope.interface import Interface

    class IReferenceable(Interface):
        pass


logger = logging.getLogger("imio.dms.mail: events")


def item_copied(obj, event):
    """OFS.item copying"""
    if get_site_root_relative_path(event.original) in ("/templates/om", "/templates/oem"):
        api.portal.show_message(
            message=_(
                u"You cannot copy this item '${title}' ! If you are in a table, you have to "
                u"use the buttons below the table.",
                mapping={"title": event.original.Title().decode("utf8")},
            ),
            request=event.original.REQUEST,
            type="error",
        )
        raise Redirect(event.original.REQUEST.get("HTTP_REFERER"))
    # we can't modify obj because it's sometimes the original object, not yet in the target directory
    event.original.REQUEST.set("_copying_", True)


def item_added(obj, event):
    """OFS.item added"""
    req = api.env.getRequest()
    if req and req.get("_copying_", False) and IProtectedItem.providedBy(obj):
        noLongerProvides(obj, IProtectedItem)


def item_moved(obj, event):
    """OFS.item removed, cut or renamed (event also called for added and pasted)"""
    if IObjectWillBeRemovedEvent.providedBy(event) or event.oldParent:  # deletion  # cut or rename
        if IProtectedItem.providedBy(obj) and not check_zope_admin():
            api.portal.show_message(
                message=_(
                    u"You cannot delete, cut or rename this item '${title}' !",
                    mapping={"title": safe_unicode(obj.Title())},
                ),
                request=obj.REQUEST,
                type="error",
            )
            obj.REQUEST.RESPONSE.redirect(obj.absolute_url())  # needed for delete_confirmation
            raise Redirect(obj.REQUEST.get("HTTP_REFERER"))  # needed for "normal" delete


def replace_contact_list(obj, fieldname):
    """
    Replace ContactList in contact field
    """
    value = getattr(obj, fieldname)
    if not value:
        return False
    newvalue = []
    objs = []
    changed = False
    for relation in value:
        if not relation.isBroken() and relation.to_object:
            to_obj = relation.to_object
            if to_obj.portal_type == "contact_list":
                changed = True
                intids = getUtility(IIntIds)
                # contact_list.contacts is a ContactList field
                for rel in to_obj.contacts:
                    if not rel.isBroken() and rel.to_object and rel.to_object not in objs:
                        objs.append(rel.to_object)
                        newvalue.append(RelationValue(intids.getId(rel.to_object)))
            elif to_obj not in objs:
                objs.append(to_obj)
                newvalue.append(relation)
    if changed:
        setattr(obj, fieldname, newvalue)
        orig_updateRelations(obj, None)
    return changed


# DMSDOCUMENT


def reindex_replied(objs):
    """Reindex replied incoming mails"""
    for im in objs:
        im.reindexObject(["markers"])
        # it also modify the im annotation
        # actionspanel cache depends now on imio.helpers.cache.obj_modified (testing annotations too)


def _get_replied_ids(obj, from_obj=False):
    objs = []
    if obj.portal_type == "dmsoutgoingmail":
        intids = queryUtility(IIntIds)
        if from_obj:
            rels = obj.reply_to or []
        else:
            catalog = queryUtility(ICatalog)
            if catalog is None:  # to avoid error when deleting site
                return objs
            rels = catalog.findRelations({"from_id": intids.queryId(obj), "from_attribute": "reply_to"})
        for rel in rels:
            if not rel.isBroken() and rel.to_object.portal_type != "dmsoutgoingmail":
                objs.append(intids.getObject(rel.to_id))
    return objs


def remove_relations(obj, event):
    """Overrides of z3c.relationfield.event.removeRelations to know removed linked ims."""
    ims = _get_replied_ids(obj)
    orig_removeRelations(obj, event)
    reindex_replied(ims)


def update_relations(obj, event):
    """Overrides of z3c.relationfield.event.updateRelations to know removed linked ims."""
    old_ims = _get_replied_ids(obj)
    orig_updateRelations(obj, event)
    new_ims = _get_replied_ids(obj, from_obj=True)
    # get removed and new only, not unchanged
    res = []
    for im in old_ims:
        if im not in new_ims:
            res.append(im)
        else:
            new_ims.remove(im)
    reindex_replied(res + new_ims)


def dmsdocument_added(mail, event):
    """
    Replace ContactList in contact field.
    """
    if mail.portal_type in GE_CONFIG["imail_group_encoder"]["pt"]:
        if replace_contact_list(mail, "sender"):
            mail.reindexObject(
                [
                    "sender",
                ]
            )
        if api.portal.get_registry_record("imio.dms.mail.browser.settings.IImioDmsMailConfig.imail_group_encoder"):
            ensure_set_field(mail, "creating_group", default_creating_group())
    elif mail.portal_type in GE_CONFIG["omail_group_encoder"]["pt"]:
        if replace_contact_list(mail, "recipients"):
            mail.reindexObject(
                [
                    "recipients",
                ]
            )
        reindex_replied(_get_replied_ids(mail, from_obj=True))
        if api.portal.get_registry_record("imio.dms.mail.browser.settings.IImioDmsMailConfig.omail_group_encoder"):
            ensure_set_field(mail, "creating_group", default_creating_group())
    fill_categories_from_folders(mail)


def dmsdocument_modified(mail, event):
    """
    Replace the batch creator by the editor.
    Replace ContactList in contact field.
    Updates contained tasks.
    """
    # owner
    moi = mail.owner_info()
    if moi and moi.get("id") == "scanner":
        user = api.user.get_current()
        userid = user.getId()
        # pass if the container is modified when creating a sub element
        if userid == "scanner":
            return
        pcat = getToolByName(mail, "portal_catalog")
        path = "/".join(mail.getPhysicalPath())
        brains = pcat.unrestrictedSearchResults(path=path)
        for brain in brains:
            obj = brain._unrestrictedGetObject()
            creators = list(obj.creators)
            # change creator metadata
            if "scanner" in creators:
                creators.remove("scanner")
            if userid is not None and userid not in creators:
                creators.insert(0, userid)
            obj.setCreators(creators)
            # change owner with acl_users user !! (otherwise getOwner() fails)
            obj.changeOwnership(api.portal.get_tool("acl_users").getUserById(userid))
            # change Owner role
            owners = obj.users_with_local_role("Owner")
            if "scanner" in owners:
                obj.manage_delLocalRoles(["scanner"])
            if userid not in owners:
                roles = list(obj.get_local_roles_for_userid(userid))
                roles.append("Owner")
                obj.manage_setLocalRoles(userid, roles)
            obj.reindexObject()
        # mail.reindexObjectSecurity()  not needed with previous reindex ?!

    # contact list
    if mail.portal_type in ("dmsincomingmail", "dmsincoming_email"):
        replace_contact_list(mail, "sender")
    elif mail.portal_type == "dmsoutgoingmail":
        replace_contact_list(mail, "recipients")

    # sign_request
    if mail.portal_type == "sign_request":
        return

    fill_categories_from_folders(mail)

    if not event.descriptions:
        return
    mod_attr = [name for at in event.descriptions if base_hasattr(at, "attributes") for name in at.attributes]
    # in plone.app.workflow.browser.sharing.py, the request is given in descriptions !
    # notify(LocalrolesModifiedEvent(self.context, self.request))
    if not mod_attr:
        return

    # tasks: update parents_assigned_groups field on children tasks following treating_groups value
    updates = []
    adapted = getAdapter(mail, ITaskContainerMethods)
    fields = adapted.get_parents_fields()
    for field in fields:
        for dic in fields[field]:
            fieldname = dic["prefix"] and "%s.%s" % (dic["prefix"], dic["at"]) or dic["at"]
            if fieldname in mod_attr:
                updates.append(field)
                break
    for field in updates:
        adapted.set_lower_parents_value(field, fields[field])

    # check if the treating_groups is changed while the state is on a service validation level
    if "treating_groups" in mod_attr:
        doit = True
        while doit:
            obsolete, state, config = mail.is_n_plus_level_obsolete()
            if obsolete:
                mail.do_next_transition(state=state, config=config)
            else:
                doit = False


def dmsdocument_removed(mail, event):
    """Delete subfolder if empty"""
    # If we are just after link_integrity check, we don't do anything...
    # Not working
    # if mail.REQUEST.get('_link_integrity_check_', False):
    #     mail.REQUEST.set('_link_integrity_check_', False)
    #     return
    parent = mail.__parent__
    # confirmed = mail.REQUEST.get('HTTP_REFERER').endswith('delete_confirmation?')
    if False and IHideFromBreadcrumbs.providedBy(parent) and not parent.objectIds():
        api.content.delete(obj=parent)
        # mail.REQUEST.response.redirect(api.portal.get()[MAIN_FOLDERS[mail.portal_type]].absolute_url())


def im_edit_finished(mail, event):
    """ """
    user = api.user.get_current()
    if not user.has_permission("View", mail):
        portal = api.portal.get()
        redirect_to_url = api.portal.get().absolute_url()
        col_path = "%s/incoming-mail/mail-searches/all_mails" % portal.absolute_url_path()
        brains = portal.portal_catalog.unrestrictedSearchResults(path={"query": col_path, "depth": 0})
        if brains:
            redirect_to_url = "%s/incoming-mail/mail-searches#c1=%s" % (redirect_to_url, brains[0].UID)
        # add a specific portal_message before redirecting the user
        msg = _(
            "redirected_after_edition",
            default="You have been redirected here because you do not have "
            "access anymore to the element you just edited.",
        )
        portal["plone_utils"].addPortalMessage(msg, "warning")
        response = mail.REQUEST.response
        response.redirect(redirect_to_url)


def dmsdocument_transition(mail, event):
    """
    update indexes after a transition
    """
    # TODO must use in a second time the future imio.helpers reindex_object
    mail.portal_catalog.reindexObject(mail, ["state_group"], update_metadata=0)


def dmsincomingmail_transition(mail, event):
    """When closing an incoming mail, add the assigned_user if necessary."""
    if event.transition and event.transition.id == "close" and mail.assigned_user is None:
        userid = event.status["actor"]
        if is_in_user_groups(
            suffixes=IM_EDITOR_SERVICE_FUNCTIONS, org_uid=mail.treating_groups, user=api.user.get(userid)
        ):
            mail.assigned_user = userid
            # TODO must use in a second time the future imio.helpers reindex_object
            mail.portal_catalog.reindexObject(mail, ["assigned_user"], update_metadata=0)


def sign_approve_before_transition(mail, event):
    """
    On outgoing mail and sign request, block entering the approval/signing process while a file has an invalid
    sign/approve combination. Both entry transitions are guarded: ``propose_to_approve`` and ``propose_to_be_signed``.
    Only checked from a state before "to_approve": the automatic post-approval transition must never fail.
    """
    if (
        event.transition
        and event.transition.id in ("propose_to_approve", "propose_to_be_signed")
        and mail.approval().is_state_before_approve(state=event.old_state.id)
    ):
        invalid = mail.approval().invalid_sign_approve_files()
        if invalid:
            raise Invalid(
                _(
                    u"The following file(s) have an invalid signature/approval combination "
                    u"(a file to be signed must also be approved, and vice versa): ${files}.",
                    mapping={"files": u", ".join(safe_unicode(f.Title()) for f in invalid)},
                )
            )


def start_seal_session(obj, approval):
    """Add the files to sign of obj to a seal session and send it (seal without real signer)."""
    for f in obj.values():
        if f.portal_type in ("dmsommainfile", "dmsappendixfile") and f.to_sign:
            approval.add_file_to_approval(f.UID())
    added, msg = approval.add_mail_files_to_session()
    api.portal.show_message(
        message=msg,
        request=obj.REQUEST,
        type=added and "info" or "error",
    )
    if added:
        seal_code = get_esign_registry_seal_code()
        seal_email = get_esign_registry_seal_email()
        if not seal_code:
            api.portal.show_message(
                message=_("Seal code must be defined in eSign settings before sending session"),
                request=obj.REQUEST,
                type="error",
            )
        if not seal_email:
            api.portal.show_message(
                message=_("Seal email must be defined in eSign settings before sending session"),
                request=obj.REQUEST,
                type="error",
            )
        if seal_code and seal_email:
            for sid in approval.session_ids:
                ExternalSessionCreateView(obj, obj.REQUEST)(session_id=sid)


def dmsoutgoingmail_transition(mail, event):
    """When closing an outgoing mail, add the outgoing_date if necessary."""
    if event.transition and event.transition.id == "mark_as_sent" and mail.outgoing_date is None:
        mail.outgoing_date = datetime.datetime.now()
        # TODO must use in a second time the future imio.helpers reindex_object
        mail.portal_catalog.reindexObject(mail, idxs=("in_out_date",), update_metadata=0)
    if event.transition and event.transition.id in ("propose_to_approve", "propose_to_be_signed"):
        warn_outdated_generated_files(mail)
    if event.transition and event.transition.id == "propose_to_approve":
        approval = OMApprovalAdapter(mail)
        approval.start_approval_process()

    # seal without real signer: no approval, the files go directly to a seal session
    if (event.transition and event.transition.id == "propose_to_be_signed" and mail.seal
            and not has_real_signers(mail.signers)):
        start_seal_session(mail, OMApprovalAdapter(mail))
    # TODO for esign mails, check if to_sign and approved files have a pdf version


def get_active_signer_substitutes(today=None):
    """Return a dict {absent_signer_uid: substitute_signer_uid} of substitutes valid at `today`."""
    if today is None:
        today = datetime.date.today()
    substitutes = {}
    signer_substitutes = api.portal.get_registry_record("omail_signer_substitutes", IImioDmsMailConfig, [])
    for sub in signer_substitutes:
        absent = sub["absent_signer"]
        if absent in substitutes:
            continue
        if sub["valid_until"] and datetime.datetime.strptime(sub["valid_until"], "%Y/%m/%d").date() < today:
            continue
        if sub["valid_from"] and datetime.datetime.strptime(sub["valid_from"], "%Y/%m/%d").date() > today:
            continue
        substitutes[absent] = sub["substitute_signer"]
    return substitutes


def apply_substitutes_to_signers(signers, substitutes=None):
    """Replace each signer by its active substitute (when one is defined).

    Returns a new list of signer dicts. The _empty_ placeholder is left untouched.
    """
    if substitutes is None:
        substitutes = get_active_signer_substitutes()
    result = []
    for signer in signers:
        new_signer = dict(signer)
        effective = new_signer.get("signer")
        if effective and effective != u"_empty_" and effective in substitutes:
            new_signer["signer"] = substitutes[effective] or effective
        result.append(new_signer)
    return result


def _apply_signer_rules(obj, registry_key, esign_default):
    """Compute and set obj.signers / seal / esign from the configured signer rules.

    Shared implementation for outgoing mail (``omail_signer_rules``) and signing request
    (``request_signer_rules``). The mail_type / send_modes filters are only applied when the
    rule defines them and the object carries the corresponding attribute (signing requests
    have neither), so they are simply skipped for signing requests.

    Resets obj.signers to [], obj.seal to False and obj.esign to esign_default, then applies matching rules.
    Returns True if at least one signer rule was applied. May raise Invalid on inconsistent rules.
    """
    today = datetime.date.today()
    rules_applied = False
    obj.signers = []
    obj.seal, obj.esign = False, esign_default
    signer_rules = api.portal.get_registry_record(registry_key, IImioDmsMailConfig, [])
    substitutes = get_active_signer_substitutes(today)
    used_numbers = set()
    used_signers = set()
    for signer in signer_rules:
        if signer["treating_groups"] and obj.treating_groups not in signer["treating_groups"]:
            continue
        if signer.get("mail_types") and getattr(obj, "mail_type", None) not in signer["mail_types"]:
            continue
        if signer.get("send_modes") and not (set(getattr(obj, "send_modes", None) or []) & set(signer["send_modes"])):
            continue
        if not _evaluateExpression(obj, expression=signer["tal_condition"]):
            continue
        rules_applied = True

        # Once a signer number is already applied, this number must be skipped
        if signer["number"] in used_numbers:
            continue
        used_numbers.add(signer["number"])

        if signer["number"] == 0:
            obj.seal = signer["signer"] == u"_seal_"
            continue
        elif signer["number"] == 1:
            obj.esign = signer.get("esign", False)

        effective_signer = signer["signer"]
        if effective_signer != u"_empty_" and effective_signer in substitutes:
            effective_signer = substitutes[effective_signer] or signer["signer"]

        person = None
        if effective_signer != u"_empty_":
            signer_hp = uuidToObject(effective_signer, unrestricted=True)
            person = signer_hp.get_person()
        if person:
            if person.UID() in used_signers:
                raise Invalid(
                    _(
                        u"You cannot have the same signer (${signer_title}) multiple times ! "
                        u"You have to adapt the rules !",
                        mapping={"signer_title": person.get_title()},
                    )
                )
            used_signers.add(person.UID())

        obj.signers.append(
            {
                "number": signer["number"],
                "signer": effective_signer,
                "editor": signer["editor"],
                "approvings": signer["approvings"],
            }
        )
    # a seal without real signer is an electronic seal-only signature
    if obj.seal and not has_real_signers(obj.signers):
        obj.esign = True
    check_signing_combination(obj)
    return rules_applied


def apply_signer_rules(mail):
    """Compute and set mail.signers / seal / esign from the outgoing mail signer rules."""
    return _apply_signer_rules(mail, "omail_signer_rules", False)


def apply_request_signer_rules(request):
    """Compute and set request.signers / seal / esign from the signing request signer rules."""
    # a signing request is always electronic
    return _apply_signer_rules(request, "request_signer_rules", True)


def get_generated_signing_values(mail):
    """Return the mail signing values rendered in a generated document: signers details, esign and seal."""
    return {"signers": OMApprovalAdapter(mail).signers_details, "esign": bool(mail.esign), "seal": bool(mail.seal)}


def warn_outdated_generated_files(mail):
    """Warn when main files were generated with other signing values than the current mail ones.

    Files generated before the signing values were stored are ignored."""
    current = get_generated_signing_values(mail)
    titles = [safe_unicode(obj.Title()) for obj in mail.objectValues()
              if obj.portal_type == "dmsommainfile"
              and IAnnotations(obj).get(GENERATED_SIGNING_KEY, current) != current]
    if titles:
        api.portal.show_message(
            message=translate(
                _(u"The following documents have been generated with other signers than the current "
                  u"ones. You may have to delete and generate them again: ${titles}.",
                  mapping={"titles": u", ".join(titles)}),
                context=mail.REQUEST),
            request=mail.REQUEST,
            type="warning",
        )


def dmsoutgoingmail_modified(mail, event):
    """Mainly set signers.value following omail_signers_origin mode:

    - "rules": signers come from the signer rules only. Set _empty_ value if no rules applies
    - "template_first": do nothing here. Copy the template signers when generating from template; if the template
      defines none, fall back to the signer rules.
    - "rules_first": signers come from the signer rules first. Set [] if not rules applies; the template will then
      be used as a fallback.

    When no mode provide any signer, an _empty_ value is finally set.
    """
    # Do not update signers field if mail is sent or to be signed
    mail_state = api.content.get_state(mail)
    if mail_state in ("sent", "signed", "to_approve", "to_be_signed"):
        return

    signers_update = False
    signers_origin = api.portal.get_registry_record("omail_signers_origin", IImioDmsMailConfig, u"rules")
    # Update signers field only if no signing values. In "template_first" mode, signers are defined later, at
    # the first template generation (see browser.documentgenerator._copy_template_signers).
    if not has_signing_values(mail) and signers_origin in (u"rules", u"rules_first"):
        rules_applied = apply_signer_rules(mail)
        if rules_applied and not mail.signers:
            mail.signers = get_empty_signers_value()
        signers_update = rules_applied or bool(mail.signers)
    if not mail.signers and signers_origin == u"rules":
        # if no signers, we add an empty one to not do again automatic assignment at next modification
        mail.signers = get_empty_signers_value()
        signers_update = True
    # check if this is the signers field that is modified
    mod_attr = [name for at in event.descriptions or [] if base_hasattr(at, "attributes") for name in at.attributes]
    if signers_update or "ISigningBehavior.signers" in mod_attr:
        if mail.signers:
            mail.signers.sort(key=itemgetter("number"))
        approval = OMApprovalAdapter(mail)
        # An emptied signers field must also resync the annotation. In "template_first" / "rules_first"
        # waiting state, both sides are empty: nothing to do.
        if mail.signers or approval.signers:
            try:
                approval.update_signers()
            except ValueError as e:
                raise Invalid(translate(e.message, context=mail.REQUEST))
        warn_outdated_generated_files(mail)


def dmsoutgoingmail_added(mail, event):
    """If the content is manually created, we call the modified event after creation to set signers."""
    if mail.title:  # TODO handle email correctly ! owner info is different from scanner ?
        zope.event.notify(ObjectModifiedEvent(mail, Attributes(ISigningBehavior, "ISigningBehavior.signers")))


def sign_request_transition(request, event):
    """Start the approval process when proposed to approve, or the seal session when a seal-only request
    is proposed to be signed."""
    if event.transition and event.transition.id == "propose_to_approve":
        approval = SignRequestApprovalAdapter(request)
        approval.start_approval_process()
    # seal without real signer: no approval, the files go directly to a seal session
    if (event.transition and event.transition.id == "propose_to_be_signed" and request.seal
            and not has_real_signers(request.signers)):
        start_seal_session(request, SignRequestApprovalAdapter(request))


def sign_request_modified(request, event):
    """Apply the request signer rules (when signers are still empty) and update the approval annotation.

    Signers are computed from request_signer_rules only when still empty; if no rule matches,
    signers are left empty (to be filled manually)."""
    # Do not update signers field if request is being signed or already signed
    request_state = api.content.get_state(request)
    if request_state in ("signed", "closed", "to_approve", "to_be_signed"):
        return
    signers_update = False
    if not has_signing_values(request):
        signers_update = apply_request_signer_rules(request)
    # check if this is the signers field that is modified
    mod_attr = [name for at in event.descriptions or [] if base_hasattr(at, "attributes") for name in at.attributes]
    if signers_update or "ISignRequestSigningBehavior.signers" in mod_attr:
        if request.signers:
            request.signers.sort(key=itemgetter("number"))
        approval = SignRequestApprovalAdapter(request)
        # An emptied signers field must also resync the annotation.
        if request.signers or approval.signers:
            try:
                approval.update_signers()
            except ValueError as e:
                raise Invalid(translate(e.message, context=request.REQUEST))


def sign_request_added(request, event):
    """If the content is manually created, we call the modified event after creation to set signers."""
    if request.title:
        zope.event.notify(ObjectModifiedEvent(
            request, Attributes(ISignRequestSigningBehavior, "ISignRequestSigningBehavior.signers")))


def dv_handle_file_creation(obj, event):
    """Intermediate function to avoid converting some files in documentviewer"""
    if obj.portal_type in DV_AVOIDED_TYPES:
        return
    # Can be yet improved by rejecting a specific marker interfaces
    handle_file_creation(obj, event)


def reference_document_removed(obj, event):
    """
    Check if there is a relation with another Document.
    Like collective.contact.core.subscribers.referenceRemoved.
    Where referenceObjectRemoved is also used
    """
    request = aq_get(obj, "REQUEST", None)
    if not request:
        return
    # if '_link_integrity_check_' not in request:
    #     request.set('_link_integrity_check_', True)
    storage = ILinkIntegrityInfo(request)
    # confirmed = request.get('HTTP_REFERER').endswith('delete_confirmation?')

    catalog = queryUtility(ICatalog)
    intids = queryUtility(IIntIds)
    if catalog is None or intids is None:
        return

    obj_id = intids.queryId(obj)

    # find all relations that point to us
    for rel in catalog.findRelations({"to_id": obj_id, "from_attribute": "reply_to"}):
        storage.addBreach(rel.from_object, rel.to_object)
    # find relations we point
    for rel in catalog.findRelations({"from_id": obj_id, "from_attribute": "reply_to"}):
        storage.addBreach(rel.to_object, rel.from_object)


# VARIOUS


def task_transition(task, event):
    """
    update indexes after a transition
    """
    # TODO must use in a second time the future imio.helpers reindex_object
    task.portal_catalog.reindexObject(task, ["state_group"], update_metadata=0)

    if event.transition:
        if event.transition.id == "do_to_assign":
            task.auto_to_do_flag = False
            # Set auto_to_do_flag on task if :
            # assigned_user is set OR
            # level n_plus_1 is not there OR
            # users in level n_plus_1
            if task.assigned_user:
                task.auto_to_do_flag = True
            elif not [
                dic
                for dic in get_applied_adaptations()
                if dic["adaptation"] == "imio.dms.mail.wfadaptations.TaskServiceValidation"
            ]:
                task.auto_to_do_flag = True
            else:
                transitions_levels = get_dms_config(["transitions_levels", "task"])
                if task.assigned_group and transitions_levels["created"][task.assigned_group][0] != "do_to_assign":
                    task.auto_to_do_flag = True
        elif event.transition.id == "back_in_to_assign":
            # Remove auto_to_do_flag on task.
            task.auto_to_do_flag = False


def _correct_to_sign(file_obj):
    """Correct to_sign value following mimetype.

    :param file_obj: dmsommainfile or dmsappendixfile
    :return: True if to_sign has been changed
    """
    if getattr(file_obj.__parent__, "esign", False) and getattr(file_obj, "to_sign", False):
        mimetype = get_contenttype(file_obj.file)
        if mimetype in get_allowed_content_types(esign=True, portal_type=file_obj.__parent__.portal_type):
            return False  # no modification
        file_obj.to_sign = False
        file_obj.to_approve = False
        category_object = get_category_object(file_obj, file_obj.content_category)
        update_categorized_elements(
            file_obj.__parent__, file_obj, category_object, limited=True, sort=False, logging=True
        )
        api.portal.show_message(
            message=_(
                u"The file '${file_title}' cannot be electronically signed because its type is not allowed. "
                u"It has been removed from the signing and approval process.",
                mapping={"file_title": safe_unicode(file_obj.Title())},
            ),
            request=file_obj.REQUEST,
            type="warning",
        )
        return True
    return False


def _reset_sign_approve_in_to_approve(file_obj):
    """A file added to an outgoing mail or a sign request in "to_approve" state is neither to sign nor
    to approve: it cannot join the running approval and could not be corrected anymore.
    (Pdf files created at final approval get their esign attributes after creation.)
    """
    om_obj = file_obj.__parent__
    if om_obj.portal_type not in ("dmsoutgoingmail", "sign_request") or api.content.get_state(om_obj) != "to_approve":
        return
    if not (getattr(file_obj, "to_sign", False) or getattr(file_obj, "to_approve", False)):
        return
    file_obj.to_sign = file_obj.signed = file_obj.to_approve = file_obj.approved = False
    category_object = get_category_object(file_obj, file_obj.content_category)
    update_categorized_elements(om_obj, file_obj, category_object, limited=True, sort=False, logging=True)


def _correct_to_approve(file_obj):
    """Correct to_approve value following context.
    Keep True only if the file is approval-eligible (to_sign, approvers defined, not a pdf
    conversion, no mailing -- see OMApprovalAdapter.is_file_eligible), then add it to the approval
    process; otherwise force to False.
    """
    # handle to_approve attribute
    orig_value = getattr(file_obj, "to_approve", False)
    om_obj = file_obj.__parent__
    approval = om_obj.approval()
    new_value = bool(orig_value and approval.approvers and approval.is_file_eligible(file_obj))
    if new_value:
        approval.add_file_to_approval(file_obj.UID())
    if orig_value != new_value:  # only when passing from True to False normally
        file_obj.to_approve = new_value
        category_object = get_category_object(file_obj, file_obj.content_category)
        update_categorized_elements(om_obj, file_obj, category_object, limited=True, sort=False, logging=True)


def _correct_to_print(file_obj):
    """Automatically set to_print following file type and esign mode.

    - dmsappendixfile -> always False, None (deactivated) when not printable (not a pdf)
    - dmsommainfile   -> True when the parent mail esign is off, else False
    """
    om = file_obj.__parent__
    if file_obj.portal_type == "dmsappendixfile":
        new_value = False if IIconifiedPrintable(file_obj).is_printable else None
    elif file_obj.portal_type == "dmsommainfile":
        new_value = not getattr(om, "esign", False)
    else:
        return
    try:
        category = get_category_object(file_obj, getattr(file_obj, "content_category", "_none"))
    except KeyError:
        return
    if new_value:
        category_group = category.get_category_group()
        if not category_group.to_be_printed_activated:
            new_value = False
    if getattr(file_obj, "to_print", None) != new_value:
        file_obj.to_print = new_value
        update_categorized_elements(om, file_obj, category, limited=True, sort=False, logging=True)


def _apply_template_first_signer_rules(mail):
    """In "template_first" mode, the signer rules are applied only when the first main document is
    generated from a template (see browser.documentgenerator._copy_template_signers). When a file is added
    otherwise (appendix or manually added main file), signers would stay empty, so we apply the rules here too.
    If the rules produce no signer, an _empty_ placeholder is set. A generated main file is added after
    _copy_template_signers has set signing values, so nothing is done for it.
    A mail without title is created by the scanner: nothing is done for it."""
    if not mail.title:
        return
    mode = api.portal.get_registry_record("omail_signers_origin", IImioDmsMailConfig, u"rules")
    if mode == u"template_first" and not has_signing_values(mail):
        apply_signer_rules(mail)
        if not mail.signers:
            mail.signers = get_empty_signers_value()
        zope.event.notify(ObjectModifiedEvent(mail, Attributes(ISigningBehavior, "ISigningBehavior.signers")))


def signing_before_transition(obj, event):
    """Refuse to advance towards signing when the acroform tags of a signable file are wrong.
    Only checked from a state before "to_approve": the automatic post-approval transition must never fail."""
    if not event.transition or event.transition.id not in ("propose_to_approve", "propose_to_be_signed") \
            or not obj.approval().is_state_before_approve(state=event.old_state.id):
        return
    if not is_esign(obj):
        return
    # the errors are listed by the acroform errors viewlet
    if acroform_errors(obj):
        raise Invalid(_(u"The transition cannot be done while signature or seal tags are wrong."))


def esign_annex_added(obj, event):
    """imio.esign on_annex_added, only for a file of an electronically signed mail."""
    if is_esign(aq_parent(obj)):
        on_annex_added(obj, event)


def esign_annex_to_sign_changed(obj, event):
    """imio.esign on_annex_to_sign_changed, only for a file of an electronically signed mail."""
    if is_esign(aq_parent(obj)):
        on_annex_to_sign_changed(obj, event)


def esign_annex_modified(obj, event):
    """imio.esign on_annex_modified, only for a file of an electronically signed mail."""
    if is_esign(aq_parent(obj)):
        on_annex_modified(obj, event)


def i_annex_added(obj, event):
    """Called for IAnnex (appendix, mainfile, annex)"""
    blacklistPortletCategory(obj)
    # needed for IAnnex globally because iconified event has been unconfigured
    categorized_content_created(obj, event)
    if obj.portal_type == "dmsmainfile":
        # we manage modification following restricted roles and without acquisition.
        # so an editor can't change a dmsmainfile
        obj.manage_permission(
            "Modify portal content", ("DmsFile Contributor", "Manager", "Site Administrator"), acquire=0
        )
        if obj.file and (obj.file.filename.endswith(".eml") or obj.file.contentType == "message/rfc822"):
            eml_preview(obj)
    elif obj.portal_type == "dmsommainfile":
        # we update parent index
        obj.__parent__.reindexObject(["enabled", "markers"])
        if obj.__parent__.portal_type == "dmsoutgoingmail":  # always True
            _apply_template_first_signer_rules(obj.__parent__)
        _reset_sign_approve_in_to_approve(obj)
        # TODO add unit tests for the following
        if getattr(obj, "to_sign", False):
            _correct_to_sign(obj)
        if getattr(obj, "to_approve", False):
            _correct_to_approve(obj)
        _correct_to_print(obj)
    elif obj.portal_type == "dmsappendixfile" and obj.__parent__.portal_type in ("dmsoutgoingmail", "sign_request"):
        if obj.__parent__.portal_type == "dmsoutgoingmail":
            _apply_template_first_signer_rules(obj.__parent__)
        _reset_sign_approve_in_to_approve(obj)
        if getattr(obj, "to_sign", False):
            _correct_to_sign(obj)
        if getattr(obj, "to_approve", False):
            _correct_to_approve(obj)
        _correct_to_print(obj)


def i_annex_will_be_removed(obj, event):
    """when an annex file will be removed"""
    if obj.portal_type in ("dmsommainfile", "dmsappendixfile") and obj.__parent__.portal_type in (
        "dmsoutgoingmail",
        "sign_request",
    ):
        try:
            portal = api.portal.get()
            pp = portal.portal_properties
        except api.portal.CannotGetPortalError:
            # When deleting site, the portal is no more found...
            return
        breach = None
        approval = obj.__parent__.approval()
        if obj.UID() in approval.files_uids:
            breach = (obj.__parent__, obj)
        if obj.UID() in [f_uid for lst in approval.pdf_files_uids for f_uid in lst]:
            c_f_uid = getattr(obj, "conv_from_uid", None)
            if c_f_uid:
                c_obj = uuidToObject(c_f_uid, unrestricted=True)
                breach = (c_obj, obj)
            else:
                breach = (obj.__parent__, obj)
        if breach:
            if approval.is_state_after_or_approve() and not check_zope_admin():
                api.portal.show_message(
                    message=_(
                        u"You cannot delete a file '${title}' part of already started esign process !",
                        mapping={"title": safe_unicode(obj.Title())},
                    ),
                    request=obj.REQUEST,
                    type="error",
                )
                obj.REQUEST.RESPONSE.redirect(obj.REQUEST.get("HTTP_REFERER"))  # needed for delete_confirmation
                raise Redirect(obj.REQUEST.get("HTTP_REFERER"))  # needed for "normal" delete
            if pp.site_properties.enable_link_integrity_checks:
                storage = ILinkIntegrityInfo(aq_get(obj, "REQUEST", None))
                storage.addBreach(*breach)


def i_annex_removed(obj, event):
    """when an annex file is removed"""
    # if IObjectRemovedEvent.providedBy(event):
    if event.object.portal_type == "Plone Site":
        return
    if not IReferenceable.providedBy(obj):
        try:
            referencedObjectRemoved(obj, event)
        except TypeError:
            pass
    if obj.portal_type in ("dmsommainfile", "dmsappendixfile") and obj.__parent__.portal_type in (
        "dmsoutgoingmail",
        "sign_request",
    ):
        current_uid = obj.UID()
        approval = obj.__parent__.approval()
        # Case 1: We are removing a file in a session. Can be a pdf from odt, a direct pdf, a sealed pdf
        session_annot = get_session_annotation()
        if current_uid in session_annot["uids"]:
            session_id = session_annot["uids"][current_uid]
            # No breach anymore via i_annex_will_be_removed if we are before to_approve state
            if session_annot["sessions"][session_id]["state"] != "draft":
                api.portal.show_message(
                    message=_(
                        u"You cannot delete a file '${title}' part of already started esign process !",
                        mapping={"title": safe_unicode(obj.Title())},
                    ),
                    request=obj.REQUEST,
                    type="error",
                )
                obj.REQUEST.RESPONSE.redirect(obj.REQUEST.get("HTTP_REFERER"))  # needed for delete_confirmation
                raise Redirect(obj.REQUEST.get("HTTP_REFERER"))  # needed for "normal" delete
            # we remove this pdf_file from session and annotation
            getMultiAdapter((obj, obj.REQUEST), name="remove-item-from-esign-session").actions()
            esign_audit(
                "delete_file_1",
                "mail={} session={} file={}".format(obj.__parent__.UID(), session_id, current_uid)
            )
        # Case 3: we are removing a pdf file not in a session but referenced in the approval annotation
        else:
            approval.remove_pdf_file_from_approval(current_uid)

        # Case 2: We are removing a source file: odt or direct pdf
        if current_uid in approval.files_uids:
            file_index = approval.files_uids.index(current_uid)
            if approval.pdf_files_uids[file_index] and approval.pdf_files_uids[file_index][0] != current_uid:
                api.portal.show_message(
                    message=_(
                        u"You cannot delete a file '${title}' when there are still linked pdf files !",
                        mapping={"title": safe_unicode(obj.Title())},
                    ),
                    request=obj.REQUEST,
                    type="error",
                )
                obj.REQUEST.RESPONSE.redirect(obj.REQUEST.get("HTTP_REFERER"))  # needed for delete_confirmation
                raise Redirect(obj.REQUEST.get("HTTP_REFERER"))  # needed for "normal" delete
            # The file may be a user-uploaded annex, try to remove it from session
            remove_files_from_session([current_uid])
            approval.remove_file_from_approval(current_uid)
            esign_audit(
                "delete_file_2",
                "mail={} session=x file={}".format(obj.__parent__.UID(), current_uid)
            )


def dmsmainfile_modified(dmf, event):
    """
    Update the SearchableText mail index
    """
    idx = []
    if dmf.portal_type == "dmsommainfile":
        idx = ["markers", "enabled"]
    if event.descriptions:
        for desc in event.descriptions:
            if not base_hasattr(desc, "attributes"):
                continue
            if desc.interface == IScanFields and "IScanFields.scan_id" in desc.attributes:
                idx.append("SearchableText")
                break
            if desc.interface == IDmsFile and "file" in desc.attributes:
                if dmf.file.filename.endswith(".eml") or dmf.file.contentType == "message/rfc822":
                    eml_preview(dmf)
                    if u"." in dmf.title and dmf.title != dmf.file.filename:
                        dmf.title = dmf.file.filename
                        dmf.reindexObject()
    # we update parent index
    if idx:
        dmf.__parent__.reindexObject(idx)


def dmsappendixfile_added(obj, event):
    """Set delete permission when a dmsappendixfile is added.
    Remove left portlet."""
    obj.manage_permission("Delete objects", ("Contributor", "Editor", "Manager", "Site Administrator"), acquire=1)


def imiodmsfile_added(obj, event):
    """when an om file is added"""
    # we check if the file is added manually or generated
    if obj.scan_id and obj.id == obj.scan_id:  # generated
        obj.generated = 1
    # we update parent index
    obj.__parent__.reindexObject(["enabled", "markers"])


def imiodmsfile_iconified_attr_changed(obj, event):
    """When an iconified attribute is changed. Not used for the moment."""
    if event.attr_name == "approved":
        if event.is_created:
            return
        fil = event.object  # noqa F841


def dexterity_transition(obj, event):
    """
    Dexterity content transition
    """
    obj.setModificationDate(DateTime())
    # metadata will be reindexed after by transition
    # TODO must use in a second time the future imio.helpers reindex_object
    obj.portal_catalog.reindexObject(obj, ["modified", "ModificationDate", "Date"], update_metadata=0)


# CONFIGURATION


def contact_plonegroup_change(event):
    """Event handler when contact.plonegroup records are modified.

    * update workflow dms config (new groups).
    * invalidate vocabulary caches.
    * set localroles on contacts for _encodeur groups.
    * set Contributor localrole on the requests folder for _demand_sign groups.
    * add a directory by organization in templates/om, templates/oem and contacts/contact-lists-folder.
    * set local roles on contacts, incoming-mail for group_encoder.
    """
    if (
        IRecordModifiedEvent.providedBy(event)
        and event.record.interfaceName
        and event.record.interface == IContactPlonegroupConfig
    ):
        registry = getUtility(IRegistry)
        s_orgs = get_registry_organizations()
        s_fcts = get_registry_functions()
        if not s_fcts or not s_orgs:
            return
        # we update dms config
        update_transitions_auc_config("dmsincomingmail")  # i_e ok
        update_transitions_levels_config(["dmsincomingmail", "dmsoutgoingmail", "task"])  # i_e ok
        # invalidate vocabularies caches
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.CreatingGroupVocabulary")
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.ActiveCreatingGroupVocabulary")
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.TreatingGroupsWithDeactivatedVocabulary")
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.TreatingGroupsForFacetedFilterVocabulary")

        portal = api.portal.get()
        # contributor on a contact can edit too
        for folder, editeur_too in (
            (portal["outgoing-mail"], False),
            (portal["contacts"], True),
            (portal["contacts"]["contact-lists-folder"]["common"], True),
        ):
            dic = folder.__ac_local_roles__
            for principal in dic.keys():
                if principal.endswith("_encodeur") or (editeur_too and principal.endswith("_editeur")):
                    del dic[principal]
            for uid in s_orgs:
                dic["%s_encodeur" % uid] = ["Contributor"]
                if editeur_too:
                    dic["%s_editeur" % uid] = ["Contributor"]  # an agent could add a contact on an email im
            folder._p_changed = True
        # _demand_sign groups (signing request requesters) can create in the requests folder
        if "requests" in portal and any(dic["fct_id"] == u"demand_sign" for dic in s_fcts):
            req_folder = portal["requests"]
            dic = req_folder.__ac_local_roles__
            for principal in dic.keys():
                if principal.endswith("_demand_sign"):
                    del dic[principal]
            for uid in s_orgs:
                dic["%s_demand_sign" % uid] = ["Contributor"]
            req_folder._p_changed = True
        # we add a directory by organization in templates/om
        om_folder = portal.templates.om
        oem_folder = portal.templates.oem
        # base_model = om_folder.get("main", None)
        cl_folder = portal.contacts["contact-lists-folder"]
        for uid in s_orgs:
            obj = uuidToObject(uid, unrestricted=True)
            full_title = obj.get_full_title(separator=" - ", first_index=1)
            if uid not in om_folder:
                folder = api.content.create(container=om_folder, type="Folder", id=uid, title=full_title)
                # alsoProvides(folder, IActionsPanelFolderOnlyAdd)  # made now in subscriber
                # alsoProvides(folder, INextPrevNotNavigable)
                roles = ["Reader"]
                if registry["imio.dms.mail.browser.settings.IImioDmsMailConfig.org_templates_encoder_can_edit"]:
                    roles += ["Contributor", "Editor"]
                api.group.grant_roles(groupname="%s_encodeur" % uid, roles=roles, obj=folder)
                folder.reindexObjectSecurity()
                # There is a risk to copy an unfinished template !
                # if base_model and base_model.has_been_modified():
                #     logger.info("Copying %s in %s" % (base_model, '/'.join(folder.getPhysicalPath())))
                #     try:
                #         api.content.copy(source=base_model, target=folder)
                #     except Redirect as exc:
                #         if 'controller.getViewCursor()' in repr(exc):  # missing blob (empty blobstorage)
                #             logger.error("Error copying %s in %s: %s" %
                #                          (base_model, '/'.join(folder.getPhysicalPath()), exc))
                #         else:
                #             raise exc
            if uid not in oem_folder:
                folder = api.content.create(container=oem_folder, type="Folder", id=uid, title=full_title)
                roles = ["Reader"]
                if registry["imio.dms.mail.browser.settings.IImioDmsMailConfig.org_email_templates_encoder_can_edit"]:
                    roles += ["Contributor", "Editor"]
                api.group.grant_roles(groupname="%s_encodeur" % uid, roles=roles, obj=folder)
                folder.reindexObjectSecurity()
                # if base_model and base_model.has_been_modified():
                #    logger.info("Copying %s in %s" % (base_model, '/'.join(folder.getPhysicalPath())))
                #    api.content.copy(source=base_model, target=folder)
            if uid not in cl_folder:
                folder = api.content.create(container=cl_folder, type="Folder", id=uid, title=full_title)
                folder.setLayout("folder_tabular_view")
                roles = ["Reader", "Contributor", "Editor"]
                api.group.grant_roles(groupname="%s_encodeur" % uid, roles=roles, obj=folder)
                api.group.grant_roles(groupname="%s_editeur" % uid, roles=roles, obj=folder)
                folder.reindexObjectSecurity()
        # we manage local roles to give needed permissions related to group_encoder
        options_config = {
            portal["incoming-mail"]: ["imail_group_encoder"],
            portal["outgoing-mail"]: ["omail_group_encoder"],
            portal["contacts"]: ["imail_group_encoder", "omail_group_encoder", "contact_group_encoder"],
            portal["contacts"]["contact-lists-folder"]["common"]: [
                "imail_group_encoder",
                "omail_group_encoder",
                "contact_group_encoder",
            ],
        }
        ge_config = {
            opt: api.portal.get_registry_record(
                "imio.dms.mail.browser.settings.IImioDmsMailConfig.{}".format(opt), default=False
            )
            for opt in ("imail_group_encoder", "omail_group_encoder", "contact_group_encoder")
        }

        group_encoder_config = [dic for dic in s_fcts if dic["fct_id"] == CREATING_GROUP_SUFFIX]  # noqa F812
        if group_encoder_config:
            orgs = group_encoder_config[0]["fct_orgs"]
            for folder in options_config:
                if any([ge_config[opt] for opt in options_config[folder]]):
                    dic = folder.__ac_local_roles__
                    for principal in dic.keys():
                        if principal.endswith(CREATING_GROUP_SUFFIX):
                            del dic[principal]
                    for uid in orgs:
                        dic["{}_{}".format(uid, CREATING_GROUP_SUFFIX)] = ["Contributor"]
                    folder._p_changed = True


def plonegroup_contact_changed(organization, event):
    """
    Manage an organization change
    """
    # zope.lifecycleevent.ObjectRemovedEvent : delete
    # zope.lifecycleevent.ObjectModifiedEvent : edit, rename
    # is the container who's modified at creation ?
    # bypass if we are removing the Plone Site
    if IContainerModifiedEvent.providedBy(event) or event.object.portal_type == "Plone Site":
        return
    # invalidate vocabularies caches
    invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.CreatingGroupVocabulary")
    invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.ActiveCreatingGroupVocabulary")
    invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.TreatingGroupsWithDeactivatedVocabulary")
    invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.TreatingGroupsForFacetedFilterVocabulary")
    # is the current organization a part of own organization
    organization_path = "/".join(organization.getPhysicalPath())
    if not organization_path.startswith(get_own_organization_path("unfound")):
        return
    portal = api.portal.getSite()
    pcat = portal.portal_catalog
    brains = pcat.unrestrictedSearchResults(portal_type="organization", path=organization_path)
    for brain in brains:
        obj = brain._unrestrictedGetObject()
        full_title = obj.get_full_title(separator=" - ", first_index=1)
        for base_folder in (portal["templates"]["om"], portal.contacts["contact-lists-folder"]):
            folder = base_folder.get(brain.UID)
            if folder and folder.title != full_title:
                folder.title = full_title
                folder.reindexObject(idxs=["Title", "SearchableText", "sortable_title"])
                modified(folder)


def user_related_modification(event):
    """
    Manage user modification
      * ignored Products.PluggableAuthService.interfaces.events.IPrincipalCreatedEvent
      * ignored Products.PluggableAuthService.interfaces.events.IPrincipalDeletedEvent
    """
    # we pass if the config change is not related to users
    if IConfigurationChangedEvent.providedBy(event) and not isinstance(event.context, UserDataConfiglet):
        return

    # we pass if the registry change is not related to plonegroup
    if (
        IRecordModifiedEvent.providedBy(event)
        and event.record.interfaceName
        and event.record.interface != IContactPlonegroupConfig
    ):
        return
    invalidate_cachekey_volatile_for("_users_groups_value")


def user_deleted(event):
    """
    Raises exception if user cannot be deleted
    """
    princ = event.principal
    portal = api.portal.get()
    request = portal.REQUEST

    # is protected user
    if princ in ("scanner",):
        api.portal.show_message(
            message=_("You cannot delete the user name '${user}'.", mapping={"user": princ}),
            request=request,
            type="error",
        )
        raise Redirect(request.get("ACTUAL_URL"))

    # check groups
    pg = portal.acl_users.source_groups._principal_groups  # BTree principal id: group ids tuple
    groups = pg.get(princ, [])
    if groups:
        api.portal.show_message(
            message=_("You cannot delete the user name '${user}', used in following groups.", mapping={"user": princ}),
            request=request,
            type="error",
        )
        titles = []
        for groupid in groups:
            grp = api.group.get(groupname=groupid)
            titles.append('"%s"' % (grp and safe_unicode(grp.getProperty("title")) or groupid))
        api.portal.show_message(
            message=_(
                '<a href="${url}" target="_blank">Linked groups</a> : ${list}',
                mapping={
                    "list": ", ".join(titles),
                    "url": "%s/@@usergroup-usermembership?userid=%s" % (portal.absolute_url(), princ),
                },
            ),
            request=request,
            type="error",
        )
        raise Redirect(request.get("ACTUAL_URL"))

    # search in assigned_user index
    for (idx, domain, criterias) in (
        ("assigned_user", "collective.eeafaceted.z3ctable", {}),
        ("Creator", "plone", {}),
        ("userid", "collective.contact.plonegroup", {"object_provides": IPersonnelContact.__identifier__}),
    ):
        criterias.update({idx: princ})
        brains = portal.portal_catalog.unrestrictedSearchResults(**criterias)
        if brains:
            msg = _(
                "You cannot delete the user name '${user}', used in '${idx}' index.",
                mapping={"user": princ, "idx": translate(idx, domain=domain, context=request)},
            )
            api.portal.show_message(message=msg, request=request, type="error")
            logger.error(translate(msg))
            msg = _(
                "Linked objects: ${list}",
                mapping={
                    "list": ", ".join(
                        ['<a href="%s" ' 'target="_blank">%s</a>' % (b.getURL(), safe_unicode(b.Title)) for b in brains]
                    )
                },
            )
            api.portal.show_message(message=msg, request=request, type="error")
            logger.error(translate(msg))
            raise Redirect(request.get("ACTUAL_URL"))


def group_deleted(event):
    """
    Raises exception if group cannot be deleted
    """
    group = event.principal
    portal = api.portal.get()
    request = portal.REQUEST

    # is protected group
    if group in (
        "createurs_dossier",
        "dir_general",
        "encodeurs",
        "expedition",
        "lecteurs_globaux_cs",
        "lecteurs_globaux_ce",
        "esign_watchers",
        "Administrators",
        "Reviewers",
        "Site Administrators",
    ):
        api.portal.show_message(
            message=_("You cannot delete the group '${group}'.", mapping={"group": group}),
            request=request,
            type="error",
        )
        raise Redirect(request.get("ACTUAL_URL"))

    parts = group.split("_")
    if len(parts) == 1:
        return
    group_suffix = "_".join(parts[1:])

    # invalidate vocabularies caches
    invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.CreatingGroupVocabulary")
    invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.ActiveCreatingGroupVocabulary")

    def get_query(portal_type, field_p, idx_p, org, suffix):
        fti = getUtility(IDexterityFTI, name=portal_type)
        # try:
        #     fti = getUtility(IDexterityFTI, name=portal_type)
        # except ComponentLookupError:
        #     return {}
        config = getattr(fti, "localroles", {}).get(field_p, None)
        if not config:
            return {}
        for st in config:
            if suffix in config[st]:
                return {idx_p: org}
        return {}

    # search in indexes following suffix use in type localroles
    if group_suffix in [fct["fct_id"] for fct in get_registry_functions()]:
        for (idx, field, pts, domain) in (
            ("assigned_group", "assigned_group", ["task"], "collective.eeafaceted.z3ctable"),
            (
                "treating_groups",
                "treating_groups",
                # ['dmsincomingmail', 'dmsincoming_email', 'dmsoutgoingmail', 'dmsoutgoing_email'], here under too
                ["dmsincomingmail", "dmsincoming_email", "dmsoutgoingmail"],
                "collective.eeafaceted.z3ctable",
            ),
            (
                "recipient_groups",
                "recipient_groups",
                ["dmsincomingmail", "dmsincoming_email", "dmsoutgoingmail"],
                "collective.eeafaceted.z3ctable",
            ),
            (
                "assigned_group",
                "creating_group",
                ["dmsincomingmail", "dmsincoming_email", "dmsoutgoingmail"],
                "collective.eeafaceted.z3ctable",
            ),
        ):
            for pt in pts:
                query = get_query(pt, field, idx, parts[0], group_suffix)
                if not query:
                    continue
                query.update({"portal_type": pt})
                brains = portal.portal_catalog.unrestrictedSearchResults(**query)
                if brains:
                    api.portal.show_message(
                        message=_(
                            "You cannot delete the group '${group}', used in '${idx}' index.",
                            mapping={"group": group, "idx": translate(idx, domain=domain, context=request)},
                        ),
                        request=request,
                        type="error",
                    )
                    api.portal.show_message(
                        message=_(
                            "Linked objects: ${list}",
                            mapping={
                                "list": ", ".join(
                                    [
                                        "<a " 'href="%s" target="_blank">%s</a>' % (b.getURL(), safe_unicode(b.Title))
                                        for b in brains
                                    ]
                                )
                            },
                        ),
                        request=request,
                        type="error",
                    )
                    raise Redirect(request.get("ACTUAL_URL"))

    # we update dms config
    if "n_plus_" in group:
        update_transitions_auc_config("dmsincomingmail", action="delete", group_id=group)  # i_e ok
        update_transitions_levels_config(
            ["dmsincomingmail", "dmsoutgoingmail", "task"], action="delete", group_id=group  # i_e ok
        )


def group_assignment(event):
    """
    manage the add of a user in a plone group
    """
    portal = api.portal.get()
    # check if we have a user
    if portal.acl_users.getUserById(event.principal) is None:
        req = getRequest()
        api.portal.show_message(message=_("You cannot add a group in a group !"), request=req, type="error")
        raise Redirect(req.get("HTTP_REFERER"))
    if event.group_id.endswith(CREATING_GROUP_SUFFIX):
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.ActiveCreatingGroupVocabulary")
    invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.OMSignersVocabulary")
    invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.SigningApprovingsVocabulary")
    invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.SigningRequestApprovingsVocabulary")
    invalidate_cachekey_volatile_for("collective.eeafaceted.collectionwidget.cachedcollectionvocabulary")
    # see comments in this method for tests
    invalidate_users_groups(user_id=event.principal)
    # we update dms config
    if "n_plus_" in event.group_id:
        update_transitions_auc_config("dmsincomingmail", action="add", group_id=event.group_id)  # i_e ok
        update_transitions_levels_config(
            ["dmsincomingmail", "dmsoutgoingmail", "task"], action="add", group_id=event.group_id  # i_e ok
        )
    # we manage the 'lu' label for a new assignment
    # same functions as IncomingMailInCopyGroupUnreadCriterion
    userid = event.principal
    orgs = organizations_with_suffixes([event.group_id], IM_READER_SERVICE_FUNCTIONS, group_as_str=True)
    if orgs and not ARCHIVE_SITE:
        end = datetime.datetime.now() - datetime.timedelta(days=5)
        if get_environment() != "dev":
            create_read_label_cron_task(userid, orgs, end, portal=portal)
    # we manage the personnel-folder person and held position
    create_personnel_content(userid, [event.group_id], ALL_SERVICE_FUNCTIONS)


def group_unassignment(event):
    """
    manage the remove of a user in a plone group
    """
    if event.group_id.endswith(CREATING_GROUP_SUFFIX):
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.ActiveCreatingGroupVocabulary")
    invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.OMSignersVocabulary")
    invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.SigningApprovingsVocabulary")
    invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.SigningRequestApprovingsVocabulary")
    invalidate_cachekey_volatile_for("collective.eeafaceted.collectionwidget.cachedcollectionvocabulary")
    # see comments in this method for tests
    invalidate_users_groups(user_id=event.principal)

    # we update dms config
    if "n_plus_" in event.group_id:
        update_transitions_auc_config("dmsincomingmail", action="remove", group_id=event.group_id)  # i_e ok
        update_transitions_levels_config(
            ["dmsincomingmail", "dmsoutgoingmail", "task"], action="remove", group_id=event.group_id  # i_e ok
        )
    # we manage the personnel-folder person and held position
    create_personnel_content(event.principal, [event.group_id], ALL_SERVICE_FUNCTIONS, assignment=False)


def record_modified(event):
    """Various record modification

    * for contact.core parameters: handling action following audit value
    """
    # IContactCoreParameters change
    if (
        IRecordModifiedEvent.providedBy(event)
        and event.record.interfaceName
        and event.record.interface == IContactCoreParameters
    ):
        if event.record.fieldName == "audit_contact_access":
            actions = api.portal.get_tool("portal_actions")
            action = actions.user.get("audit-contacts")
            if action:
                if not event.oldValue and event.newValue:
                    action.visible = True
                elif event.oldValue and not event.newValue:
                    action.visible = False
            # the template is generated by the action: hidden from admins when audit is off
            template = api.portal.get()["templates"].get("audit-contacts")
            if template is not None and template.enabled != bool(event.newValue):
                template.enabled = bool(event.newValue)
                template.reindexObject(idxs=["enabled"])


# CONTACT


def organization_modified(obj, event):
    """
    Update the sortable_title index
    """
    # at site removal
    if IObjectRemovedEvent.providedBy(event):
        return
    # zope.container.contained.ContainerModifiedEvent: descriptions is () when it's called after children creation
    if hasattr(event, "descriptions") and not event.descriptions:
        return
    # zope.lifecycleevent.ObjectAddedEvent: oldParent is None when creation
    if hasattr(event, "oldParent") and not event.oldParent:
        return
    pc = api.portal.get_tool("portal_catalog")
    for brain in pc.unrestrictedSearchResults(
        portal_type="organization", path="/".join(obj.getPhysicalPath()), sort_on="path"
    )[1:]:
        brain._unrestrictedGetObject().reindexObject(idxs=["sortable_title"])


def reindex_person_usages(hp):
    """Reindex the 'usages' index of the held position's person (personnel dashboard filter)."""
    person = hp.get_person()
    if person is not None:
        person.reindexObject(idxs=["usages"])


def held_position_added(obj, event):
    if IPersonnelContact.providedBy(obj):
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.OMSignersVocabulary")
        reindex_person_usages(obj)


def held_position_modified(obj, event):
    if IPersonnelContact.providedBy(obj):
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.OMSignersVocabulary")
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.SigningApprovingsVocabulary")
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.SigningRequestApprovingsVocabulary")
        mod_attr = [
            at
            for at in getattr(event, "descriptions", [])
            if base_hasattr(at, "attributes") and "IUsagesBehavior.usages" in at.attributes
        ]
        if mod_attr:
            update_approvers_settings()
            reindex_person_usages(obj)


def held_position_removed(obj, event):
    if IPersonnelContact.providedBy(obj):
        # at site removal
        if event.object.portal_type == "Plone Site":
            return
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.OMSignersVocabulary")
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.SigningApprovingsVocabulary")
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.SigningRequestApprovingsVocabulary")
        reindex_person_usages(obj)
        if "signer" in (obj.usages or []):
            update_esign_registry_signers_order()


def mark_contact(contact, event):
    """Set a marker interface on contact content."""
    if IObjectRemovedEvent.providedBy(event):
        # at site removal
        if event.object.portal_type == "Plone Site":
            return
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.OMActiveSenderVocabulary")
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.OMSenderVocabulary")
        return
    if "/plonegroup-organization" in contact.absolute_url_path():
        if not IPloneGroupContact.providedBy(contact):
            alsoProvides(contact, IPloneGroupContact)
        if INotPloneGroupContact.providedBy(contact):
            noLongerProvides(contact, INotPloneGroupContact)
        # don't check for IPersonnelContact because we can only add organization in this folder
    elif "/personnel-folder/" in contact.absolute_url_path():
        if not IPersonnelContact.providedBy(contact):
            alsoProvides(contact, IPersonnelContact)
        if INotPloneGroupContact.providedBy(contact):
            noLongerProvides(contact, INotPloneGroupContact)
        # don't check for IPloneGroupContact because we can't add organization in this folder
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.OMActiveSenderVocabulary")
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.OMSenderVocabulary")
    else:
        if not INotPloneGroupContact.providedBy(contact):
            alsoProvides(contact, INotPloneGroupContact)
        if IPloneGroupContact.providedBy(contact):
            noLongerProvides(contact, IPloneGroupContact)
        if IPersonnelContact.providedBy(contact):
            noLongerProvides(contact, IPersonnelContact)
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.OMActiveSenderVocabulary")
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.OMSenderVocabulary")

    contact.reindexObject(idxs="object_provides")


def contact_added(obj, event):
    """Ensure field is set"""
    if api.portal.get_registry_record("imio.dms.mail.browser.settings.IImioDmsMailConfig.contact_group_encoder"):
        ensure_set_field(obj, "creating_group", default_creating_group())


def contact_modified(obj, event):
    """For IObjectModifiedEvent and IAfterTransitionEvent (on add too)"""
    # at site removal
    #    if IObjectRemovedEvent.providedBy(event):
    #        return
    if IPersonnelContact.providedBy(obj):
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.OMActiveSenderVocabulary")
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.OMSenderVocabulary")
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.OMSignersVocabulary")


def personnel_contact_removed(del_obj, event):
    """
    Check if a personnel held_position is used as sender.
    """
    # only interested by held_position user
    if del_obj.portal_type == "person":
        return
    try:
        portal = api.portal.get()
        pp = portal.portal_properties
        catalog = portal.portal_catalog
    except api.portal.CannotGetPortalError:
        # When deleting site, the portal is no more found...
        return
    if pp.site_properties.enable_link_integrity_checks:
        storage = ILinkIntegrityInfo(aq_get(del_obj, "REQUEST", None))
        for brain in catalog.unrestrictedSearchResults(portal_type=["dmsoutgoingmail"], sender_index=[del_obj.UID()]):
            storage.addBreach(brain._unrestrictedGetObject(), del_obj)
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.OMActiveSenderVocabulary")
        invalidate_cachekey_volatile_for("imio.dms.mail.vocabularies.OMSenderVocabulary")


def personnel_contact_will_be_removed(del_obj, event):
    """
    Check if a personnel held_position is used in omail_signer_rules or omail_signer_substitutes.
    """
    if del_obj.portal_type == "person":
        return
    try:
        portal = api.portal.get()
        pp = portal.portal_properties
    except api.portal.CannotGetPortalError:
        # When deleting site, the portal is no more found...
        return
    if pp.site_properties.enable_link_integrity_checks:
        if is_hp_used_in_signer_rules(del_obj, []):
            storage = ILinkIntegrityInfo(aq_get(del_obj, "REQUEST", None))
            storage.addBreach(portal["outgoing-mail"], del_obj)


def cktemplate_moved(obj, event):
    """Managed the annotation for the Service template.

    Linked to creation, move, rename, delete and copy.
    """
    # TODO move it to ckeditortemplates
    if IObjectRemovedEvent.providedBy(event):
        return
    path = "/".join(obj.getPhysicalPath()[:-1])
    # skip rename or inplace copy
    if event.oldParent == event.newParent or (event.oldParent and path == "/".join(event.oldParent.getPhysicalPath())):
        return
    if "/templates/oem" not in path:
        return  # oem has been renamed
    index = path.index("/templates/oem") + 14
    subpath = path[index + 1 :]  # noqa: E203
    parts = subpath and subpath.split("/") or []
    value = u""
    if parts:
        pcat = obj.portal_catalog
        brains = pcat.unrestrictedSearchResults(
            path="{}/{}".format(path[:index], parts[0]),
            sort_on="path",
        )
        titles = {br.getPath(): br.Title for br in brains}
        values = []
        current_path = path[:index]
        for part in parts:
            current_path += "/{}".format(part)
            values.append(titles[current_path].decode("utf8"))
        value = u" - ".join(values)
    annot = IAnnotations(obj)
    annot["dmsmail.cke_tpl_tit"] = value


def conversion_finished(obj, event):
    # put a flag on the File to know that its conversion is finished
    obj.conversion_finished = True


def wsclient_configuration_changed(event):
    """call original subscriber and do more stuff"""
    if IRecordModifiedEvent.providedBy(event):
        # generated_actions changed, we need to update generated actions in portal_actions
        if event.record.fieldName == "generated_actions":
            notify_configuration_changed(event)
            portal = api.portal.get()
            ids = []
            object_buttons = portal.portal_actions.object_buttons
            portlet_actions = portal.portal_actions.object_portlet
            for object_button in object_buttons.objectValues():
                if object_button.id.startswith("plonemeeting_wsclient_action_"):
                    ids.append(object_button.id)
                    if object_button.id in portlet_actions:
                        api.content.delete(portlet_actions[object_button.id])
                    api.content.copy(object_button, portlet_actions)
            existing_pos = portlet_actions.getObjectPosition("im-listing")
            for i, aid in enumerate(ids):
                portlet_actions.moveObjectToPosition(aid, existing_pos + i)


def member_area_added(obj, event):
    obj.setConstrainTypesMode(1)
    obj.setLocallyAllowedTypes([])
    obj.setImmediatelyAddableTypes([])
    if "contact-lists" not in obj:
        folder = api.content.create(
            container=obj,
            type="Folder",
            id="contact-lists",
            title=translate("Contact lists", domain="imio.dms.mail", context=obj.REQUEST),
        )
        folder.setConstrainTypesMode(1)
        folder.setLocallyAllowedTypes(["contact_list"])
        folder.setImmediatelyAddableTypes(["contact_list"])
        folder.manage_setLocalRoles(obj.getId(), ["Reader", "Contributor", "Editor"])


def folder_added(folder, event):
    portal = api.portal.get()
    folder_path = folder.absolute_url_path()
    for main_folder in (portal.get("templates", None), portal.get("contacts", None)):
        if main_folder is None:  # creating site
            return
        main_path = main_folder.absolute_url_path()
        if folder_path.startswith(main_path):
            sub_path = folder_path[len(main_path) + 1 :]  # noqa: E203
            for sub_name in ("om/", "oem/", "contact-lists-folder/"):
                if sub_path.startswith(sub_name):  # only interested by sulfolders
                    alsoProvides(folder, IActionsPanelFolderOnlyAdd)
                    alsoProvides(folder, INextPrevNotNavigable)
                    return


def zope_ready(event):
    """Not going here in test"""
    zope_app = get_zope_root()
    site = set_site_from_package_config("imio.dms.mail", zope_app=zope_app)
    change = False
    if site:
        # Use our ramcache with patched storage
        if imio_global_cache is not None:
            if not isinstance(getUtility(IRAMCache), IMIORAMCache):
                sml = getSiteManager(site)
                sml.unregisterUtility(provided=IRAMCache)
                sml.registerUtility(component=imio_global_cache, provided=IRAMCache)
                logger.info("=> Ram cache is now {}".format(getUtility(IRAMCache)))
                setup_ram_cache()
                change = True
        else:  # temporary
            from zope.ramcache.ram import RAMCache

            if not isinstance(getUtility(IRAMCache), RAMCache):
                sml = getSiteManager(site)
                sml.unregisterUtility(provided=IRAMCache)
                from plone.memoize.ram import global_cache

                sml.registerUtility(component=global_cache, provided=IRAMCache)
                logger.info("=> Ram cache is now {}".format(getUtility(IRAMCache)))
                change = True

        # Store or refresh folders tree
        if os.getenv("INSTANCE_HOME", "").endswith("/instance1"):
            with api.env.adopt_user("admin"):
                logger.info("=> Storing folders tree annotation")
                set_folders_tree(site)
                logger.info("=> Folders storage updated")
                ret = zope_app.cputils_install(zope_app)
                ret = ret.replace("<div>Those methods have been added: ", "").replace("</div>", "")
                if ret:
                    logger.info('=> CPUtils added methods: "{}"'.format(ret.replace("<br />", ", ")))
                change = True
        # Changed permission after plone.restapi installation
        if "Anonymous" in [dic["name"] for dic in site.rolesOfPermission("plone.restapi: Use REST API")
                           if dic["selected"] == "SELECTED"]:
            logger.warning("Permission 'plone.restapi: Use REST API' is still given to Anonymous !!")
            # site.manage_permission("plone.restapi: Use REST API", ("Member",), acquire=0)

        # from Extensions.demo import disable_resources_debug_mode
        # disable_resources_debug_mode(site)
    if change:
        transaction.commit()


def i_annex_created(obj, event):
    """Set an annex title left empty to the file name, without its extension."""
    if IDmsFile.providedBy(obj):
        return
    filename = getattr(getattr(obj, "file", None), "filename", None)
    if not filename or obj.title not in (None, u"", filename):
        return
    obj.title = safe_unicode(filename).rsplit(u".", 1)[0] or safe_unicode(filename)


def imiodmsfile_modified(obj, event):
    """Refresh the outgoing mail view of the user who saved the file, in Collabora or ZopeEdit (WebDAV PUT),
    once its preview is rebuilt.

    ServerSentEvents handles it like an edited generated file.
    """
    request = getRequest()
    if request is None:
        return
    if COLLABORA_CALLBACK in (request.get("PATH_INFO") or "") or request.get("REQUEST_METHOD") == "PUT":
        obj.generated = 3
        obj.edited_by = api.user.get_current().getId()


def fill_categories_from_folders(mail):
    """Set empty classification categories from classification folders, if activated."""
    if (
        getattr(mail, "classification_categories", None)
        or not getattr(mail, "classification_folders", None)
        or not api.portal.get_registry_record("classification_categories_from_folders", IImioDmsMailConfig, False)
    ):
        return
    categories = []
    for uid in mail.classification_folders:
        folder = uuidToObject(uid, unrestricted=True)
        if folder is None:
            continue
        folder_cats = folder.classification_categories
        if not folder_cats:
            parent = folder.cf_parent()
            if parent is not None:
                folder_cats = parent.classification_categories
        for cat in folder_cats or []:
            if cat not in categories:
                categories.append(cat)
    if categories:
        mail.classification_categories = categories
        mail.reindexObject(idxs=["classification_categories"])
