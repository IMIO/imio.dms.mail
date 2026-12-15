Changelog
=========

3.1.10 (unreleased)
-------------------

- Added the `imio-support` user at install: Reader on `templates`, password from `IMIO_SUPPORT_PASSWORD`, hidden in the dashboard user filter.
  [chris-adam]


3.1.9 (2026-12-15)
------------------

- `utils.acroform_errors`: a mailed document is no more verified about his acroform tags.
  [sgeulette]

3.1.8 (2026-12-05)
------------------

- Added `activate-light-mode` and `deactivate-light-mode` singles steps: light mode displays only the requests tab.
  [sgeulette]
- Demo site: `org_templates_encoder_can_edit` set to False by migrations (as in `configure_demo_site` step).
  [sgeulette]
- Added outgoing mail `print_status` field, filled with the date by the PDF exports (element and batch action).
  A bulk transition is not done when another action (email or print) must yet be done (DMS-1270).
  [sgeulette]
- The element PDF export is also available with a single file, returned as is or once converted.
  [sgeulette]
- Added commit when adding annexes types in examples step, so the icon_url points to existing category icon scales.
  [sgeulette]
- Added "Export to zip" action and batch action on incoming and outgoing mails, sign requests
  and classification folders, using the imio.annex zip forms.
  [sgeulette]
- Added Collabora edit on files and templates (DMS-1106). Added some patches (DMS-1227, DMS-1228).
  Added functional improvements (DMS-1258, DMS-1260, DMS-1261, DMS-1262, DMS-1259).
  [chris-adam,sgeulette]
- The outgoing mail view of the user who saved a file in Collabora or ZopeEdit refreshes once its preview is rebuilt (DMS-1263).
  [chris-adam,sgeulette]
- Improved templates to remove delicate keywords maybe soon banned by appy.
  [sgeulette]
- Updated `ExportToPDFBatchActionForm` after imio.annex refactoring
  [sgeulette]
- Fixed amqp consumer crash on scanned outgoing mail in `template_first` signers mode: signer rules
  are no more applied on a mail without title.
  [sgeulette,chris-adam]
- Added `docs_om_temp_deactivation` external method to temporarily disable then re-enable outgoing mail use.
  [sgeulette]
- Standardized all external methods added at site root with `docs_`. Migration corrects existing ones.
  [sgeulette]
- Unconfigured `collective.dms.basecontent` SearchableText indexer, transforming every file of a sign request at
  each reindex: a sign request SearchableText contains its id, title and description. Migration reindexes it.
  [sgeulette]
- Reindexed the scan_id given to a file added to a signing session, so its signed version is consumed (PARAF-580).
  [chris-adam,sgeulette]
- Gave to `gestion_contacts` group the Contributor and Editor roles on contacts, so its members can merge duplicates.
  [chris-adam,sgeulette]
- Added an option to fill empty mail classification categories from the classification folders (DMS-1001).
  [chris-adam]
- Ordered imio.esign signers by held position, removed ones dropped from the order (PARAF-527).
  [chris-adam]
- As Editor, an agent can mark a hand signed outgoing mail as signed (DMS-1269).
  [chris-adam,sgeulette]
- Validated the acroform signature and seal tags of the files to sign against the signers and seal (PARAF-503).
  [chris-adam,sgeulette]
- The "audit-contacts" template is disabled at install and enabled with the `audit_contact_access` setting.
  [sgeulette]
- Removed the "d-print" templates, replaced by the "Export to PDF" forms: migration deletes them.
  Removed `DocumentGenerationOMDashboardHelper` print helpers, the parent dashboard helper is used.
  [sgeulette]
- Redirected to container after a dmsmainfile or dmsommainfile is added, as for annexes.
  [sgeulette]

3.1.7 (2026-11-17)
------------------

- Added "Export to PDF" actions on dmsoutgoingmail and sign_request, using the
  imio.annex export form: before signature when neither "esign" nor "seal" is set,
  after signature otherwise.
  [sgeulette]
- Added "Export to PDF" batch actions on outgoing mail and requests dashboards.
  [sgeulette]
- Added an option in "Export to PDF before signature" batch action to put the exported mails to be signed.
  [sgeulette]
- Removed "d-print-to-sign" and "d-print-signed" templates from new sites and disabled them
  in migration: they are replaced by "Export to PDF".
  [sgeulette]
- Replaced "doc" file format by "docx" in settings and considered it in "Export to PDF".
  [sgeulette]
- Only a pdf appendix file can be set "to print" (IIconifiedPrintable adapter).
  [sgeulette]
- Added "odt", "ods" and "odp" documentviewer auto layout file types.
  [sgeulette]
- Added items count on the "requests" tab.
  [sgeulette]
- Updated robotframework tests to include electronic signature (PARAF-166).
  [chris-adam]
- Fixed "ConnectionStateError" crash when rendering datagrid fields
  in settings through robotframework tests (DMS-434).
  [chris-adam,sgeulette]
- Updated the incoming email routing and state set descriptions (DMS-1215).
  [chris-adam]
- Added DEFER_SECURITY_UPDATE env var handling in configure_group_encoder settings and wf adaptations
  [sgeulette]
- Improved file ordering in eSign session: ged files most recent first, appendices sorted alphabetically.
  [chris-adam]
- Fixed the ``@@approvals`` view listing files order (PARAF-510).
  [chris-adam]
- Improved "Approb." and "Signed" icons behavior and validation (PARAF-483).
  [chris-adam,sgeulette]
- Made the Solr sync keep the changes made on the site during the run: each object is read fresh and sent at once (DMS-1249).
  [chris-adam]
- Used DmsCategorizedObjectInfoAdapter on appendix files
  [sgeulette]
- Adapted list_last_scan to discriminate incoming mails and emails on the parent type (DMS-1235).
  [chris-adam]
- Added signer rules icon on sub-templates usage view. (PARAF-512)
  [chris-adam]
- Added consistency to signature use cases
  [sgeulette]
- Allowed ``dir_general`` group members to select any treating group on outgoing mail (DMS-823).
  [chris-adam]
- Fixed filter collision in dashboard collections (PARAF-546).
  [chris-adam,sgeulette]
- Resynced the approval annotation when the signers field is emptied (PARAF-497).
  [chris-adam]
- Warned if existing documents have been generated with different signers than the parent ones
  [sgeulette]
- Applied signer rules when a dmsommainfile is added manually first (not generated) on an outgoing mail
  with template_first mode activated. If no rule applies, set empty signers value.
  [sgeulette]
- Fixed migration problem causing bad category icon_url (PARAF-547)
  [sgeulette]
- Removed a deleted pdf file from the approval annotation even when it is not in an esign session
  [sgeulette]
- Set quick upload object_unique_id to True to avoid 'file already exists' error
  [sgeulette]
- Fixed duplicated approvers validation in signing rules (PARAF-559).
  [chris-adam]
- Fixed signing fields invariant raising a false modification error when stored values are ``None`` (PARAF-563).
  [chris-adam]
- Fixed mail type titles in outgoing mail dashboard column (SUP-56039).
  [chris-adam]
- Added a batch approval action on outgoing mail and requests "to approve" dashboards, for a signer approving for themself (PARAF-565).
  [chris-adam,sgeulette]
- Added the incoming email creating group rules setting, used when the incoming mail group encoder is activated (DMS-1252).
  [chris-adam,sgeulette]
- Activated collective.contact.core `use_type_term_to_search_contact` option: a type term (organisation,
  personne, poste, role, liste) is added in contacts SearchableText to filter by type in contact widgets (DMS-1254).
  [sgeulette]

3.1.6 (2026-08-14)
------------------

- Added icon colum to show if signers are defined on sub/templates.
  [sgeulette]
- Applied signer rules when an appendix is added first on an outgoing mail (when template_first mode).
  If no rule applies, set empty signers value.
  [sgeulette]
- Updated `Extensions/demo.py` classification tree cache invalidation to the new `iterate_over_tree_data` cache key (DMS-1216).
  [chris-adam]
- Considered seal when checking if a signer is defined on a sub/template.
  [sgeulette]
- Converted personnel-folder from z3c.table listing to faceted dashboard.
  [chris-adam, sgeulette]
- Fixed JSON quoting in localroles configuration (DMS-1218).
  [chris-adam]
- Added sign_request content to handle external documents to be signed.
  [sgeulette]
- Redirected to container after an annex is added.
  [sgeulette]
- Replaced implements by implementer
  [sgeulette]
- Document generation "d-print-to-sign" now takes into account "to_print" attribute of files. (PARAF-220)
  [chris-adam]
- Added "d-print-signed" template to bulk print signed files
  [sgeulette]
- Removed download barcode paragraph at first generation when not esigned related
  [sgeulette]
- Automatically set the "to print" flag on outgoing mail files. (PARAF-220)
  [chris-adam]
- Added action RecreateSession.
  [chris-adam,sgeulette]
- Set max_objects to 0 for some templates
  [sgeulette]
- Removed the default predefined title on annexes categories (DMS-1217).
  [chris-adam]
- An annex left without a title now takes the file name (DMS-605).
  [chris-adam]

3.1.5 (2026-06-19)
------------------

- Added temporary sub_templates_usage in Extensions/demo.py.
  [sgeulette]
- Added defer_security_update parameter on IMPreManagerValidation wf adaptation
  [sgeulette]
- Added "omail_signers_origin" option with 3 modes to define outgoing mail signers.
  [sgeulette, chris-adam]
- Removed useless settings descriptions
  [sgeulette]
- Refactored ContentCategoryGroup and ContentCategory creation
  [chris-adam, sgeulette]
- Fixed approver userid in @@manage-approvals.
  [chris-adam]
- Fixed start_approval_process audit log on unapprove_file.
  [chris-adam]
- Improved import_sign_examples to handle multiple signers
  [sgeulette]
- Do not display ownership fieldset
  [sgeulette]
- Removed IScanFields on annex type
  [sgeulette]
- Updated incoming mail_types and send_modes examples.
  [chris-adam, sgeulette]
- Fixed AttributeError (get_person) raised in is_hp_used_in_signer_rules (PARAF-477).
  [chris-adam]
- Allow removal of userid on a person if he's not in any group.
  [chris-adam]
- Fixed duplicate transitions on wfa reapply in migration 3.1.
  [chris-adam]
- Corrected css to display correctly signed icon
  [sgeulette]

3.1.4 (2026-05-29)
------------------

- Added "rename_title" action on dms files.
  [chris-adam, sgeulette]
- Added hp usages validators on modification and deletion.
  [chris-adam]
- Added Signer/Approving icon on personnel listing table.
  [chris-adam, sgeulette]
- Added send_modes field on incoming (e)mails.
  [chris-adam, sgeulette]
- Improved download barcode (type, size).
  [sgeulette, chris-adam]

3.1.3 (2026-05-08)
------------------

- Do not release this package.
  [sgeulette]
- Avoided attribute error in template when classification_folders is missing.
  [sgeulette]
- Moved upgrade steps from profiles.zcml to upgrades.zcml
  [sgeulette]
- Removed signing fieldset if no field inside.
  [chris-adam]
- Removed ApprovedColumn if no approvers.
  [chris-adam]
- Improved manage_fields to handle separately and correctly display and edit fields.
  [sgeulette]
- Added mnb and fnb parameters on `import_sign_examples` function
  [sgeulette]
- Do not limit approvals table results to batchSize
  [sgeulette]
- Added ExpandableDataGridField widget with a new manipulator button to expand/collapse a datagrid row.
  [chris-adam]
- Added button to update categorized elements
  [chris-adam]
- Added versions table in edit mode, removed useless columns and made clickable columns not clickable
  [chris-adam, sgeulette]

3.1.2 (2026-04-24)
------------------

- Added download QR code page to not generated file to be signed.
  [chris-adam, sgeulette]
- Added signer substitutes table.
  [chris-adam]
- Do not include seal field by default when activating esign
  [sgeulette]
- Updated to_print adaptation to work with to_approve adaptation
  [chris-adam]

3.1.1 (2026-03-27)
------------------

- Updated front page content.
  [sgeulette]
- Corrected esign activation by reloading documentgenerator types
  [sgeulette]

3.1.0 (2026-03-26)
------------------

- Added read mode.
  [chris-adam, sgeulette]
- Added 'Signers' field on outgoing mails to select 'signer' held positions.
  [chris-adam, sgeulette]
- Added signers rules settings.
  [chris-adam, sgeulette]
- Added signed state in om workflow.
  [sgeulette]
- Added OMToApproveAdaptation wdadaptation on om workflow.
  [sgeulette]
- Added approvings mechanism (index, search, mail annotation).
  [sgeulette, chris-adam]
- Used session from imio.esign.
  [sgeulette]
- Added 'imio.annex' and iconified categories to dms files and dms appendix files.
  [sgeulette, chris-adam]
- Added esign_watchers group.
  [chris-adam]
- Added validator on person's userid.
  [chris-adam, sgeulette]
- Added eSign session creation for seal without signers.
  [chris-adam]
- Defined new Content Category Groups for dms files and appendix files.
  [chris-adam, sgeulette]
- Refactored VersionsTable into an iconified Categorizedtable.
  [chris-adam, sgeulette]
- Added behavior on Configurable POD Templates to set content category on generated documents.
  [chris-adam]
- Added eSign admin table to manage approvals.
  [chris-adam]
- Merged versions tables of GED files and appendix files.
  [chris-adam, sgeulette]
- Added 'scan_infos' on categorized elements infos.
  [chris-adam]
- Removed 'to_sign' and 'signed' fields from scanbehavior.
  [chris-adam]
- Updated omail_signer_rules validation.
  [chris-adam]
- Added allowed file formats list for DMS outgoing files.
  [chris-adam, sgeulette]
- Appendix files can now be signed.
  [chris-adam]
- Replaced default actions bar by actionspanel for iconified categories.
  [chris-adam]
- Added esign fingerpointing.
  [chris-adam]
- Added view to display esign annotations.
  [chris-adam]
- Added actions panel in signing fieldset.
  [chris-adam,sgeulette]
- Added tree struture on OMVersionsTable for eSigned files.
  [chris-adam]
- Added Session ID column on OMVersionsTable.
  [chris-adam,sgeulette]

3.0 (2021-09-30)
----------------

- Added dmsincoming_email type
  [sgeulette]
- Added classificationFolder and ClassificationCategory types
  [sgeulette]
- Added collective.ckeditortemplates
  [sgeulette]
- Added lecteurs_globaux_cs group
  [sgeulette]
- Added send_modes (attribute, column, criteria)
  [sgeulette]
- Added external reference number criteria in dashboards
  [sgeulette]
- Guarded close and mark_as_sent transitions
  [sgeulette]
- An event sets assigned_user when empty on closing
  [sgeulette]
- Added email signature template
  [sgeulette]
- Can filter on all contacts when filtering
  [sgeulette]
- Set IActionsPanelFolderOnlyAdd on templates and contactlist subfolders
  [sgeulette]
- Replaced to_print adaptation with validated state from n+1 adaptation
  [sgeulette]
- Added close transition to n+ states
  [sgeulette]
- An editor or contributor can delete an appendix file
  [sgeulette]
- A dmsmainfile can't be modified anymore by an editor
  [sgeulette]
- Done full vocabularies for faceted criteria (with deactivated at the end)
  [sgeulette]
- Added replied icon on incoming mail
  [sgeulette]
- Added receipt document
  [sgeulette]
- Added labels criterion
  [sgeulette]
- Replaced chosen widget by select2
  [sgeulette]
- Re-enabled workflow adaptation "to_print" for dmsoutgoingmail
  [sgeulette, chris-adam]
- Added setting to duplicate publipostage if multiple post sending types are checked.
  [sgeulette, chris-adam]
- Changed file read adapter for annexes
  [chris-adam]
- Set 'export users and groups' and 'all contacts export' dashboard template max object to no limit
  [chris-adam]
- Fixed LookupError in model generation after new send mode creation.
  [chris-adam]

2.3 (2020-10-08)
----------------

- Made assigned_user_check more precise and improved transition guard
  [sgeulette]

- Added n+ level validation as workflow adaptation
  [sgeulette, bleybaert]

- Added collective.contact.importexport specific pipeline
  [sgeulette]

- Added own groups users management
  [sgeulette]

- Added default value for creating_group
  [sgeulette]

- Added more precise default value for sender on a reply
  [sgeulette]

2.2 (2019-09-12)
----------------

- Added creating_group function feature to enable distinct mail encoders
  [sgeulette]

- Added Lecteurs Globaux CE plone group and local roles.
  [bleybaert]

- Added assigned user selection button
  [sgeulette]

- Added more information when selecting a contact
  [sgeulette]

- Removed actions green bar
  [sgeulette]

- Added due date default value configuration
  [bleybaert]

- Added batch actions buttons (labels, senders, recipients)
  [sgeulette]

- Added subscriber to manage 'lu' label and internal held positions for a new user assignment
  [sgeulette]

- Simplified user and group overview listings
  [sgeulette]

2.1 (2018-08-22)
----------------

- Added mailing features.
  [sgeulette]

- Incoming sender field can contain multiple values
  [sgeulette]

- Added contact lists features.
  [sgeulette]

- Replaced directory view by dashboard view
  [sgeulette]

- Added multiple reply
  [sgeulette]

- Added workflow leading icons for back and again states, in dashboard and item view
  [sgeulette]

- Added viewlet to display when a contact address field is missing
  [sgeulette]

2.0 (2017-06-02)
----------------

- Added outgoing mails models
  [sgeulette]

- Reviewed dmsoutgoingmail schema.
  [sgeulette]

- Added workflow and local roles on dmsoutgoingmail.
  [sgeulette]

- Added im collection: to treat in my group
  [sgeulette]

- Added dashboard on outgoing-mail folder
  [sgeulette]

- Added tasks tab and task behavior
  [sgeulette]

- Manage outgoing mails batch creation
  [sgeulette]

- Protect against user deletion
  [sgeulette]

1.1 (2016-04-14)
----------------

- Extends dmsincomingmail SearchableText with children's scan_id values.
  [sgeulette]

- Added count on "to do" collections
  [sgeulette]

- Added columns: mail_type, sender, task_parent
  [sgeulette]

- Added sender criteria in dashboard
  [sgeulette]

- Managing missing values for mail_type and assigned_user on IImioDmsIncomingMail
  [sgeulette]

- Added batch actions on task dashboard
  [sgeulette]

- Added transition icons
  [sgeulette]

- Added batch action to change recipient groups
  [sgeulette]

- Improvements: disable own delete on contacts, block parent portlets on contacts, add local roles for dir_general
  on contacts, corrected disabled treating_groups bug, updated voc cache, corrected transition batch
  action, added task parent on task view, added method to test user group membership, ordered css
  ordered javascript, improved validation criterion, hide dmsincomingmail creator,
  display again scan information, corrected merging permission problem
  [sgeulette]


1.0 (2016-01-25)
----------------

- Replaced collection view and main portlet by dashboard and collectionwidget portlet
  [sgeulette]

- Setup task workflow, task local roles configuration, task collections
  [sgeulette]

- Protect treating_groups field by write permission
  [sgeulette]

- Added batch change on selected items: state change, treating group change, assigned user change
  [sgeulette]

- Use elephantvocabulary of plonegroup
  [sgeulette]

- Added robot tests for screenshots
  [sgeulette]

- Upgraded and migrated collective.behavior.talcondition. Added conditions on some state collections.
  [sgeulette]

- Added unit tests to improve coverage
  [sgeulette]

- Upgraded collective.contact.plonegroup. Removed deprecated interfaces usage.
  [sgeulette]

- Include querynextprev, messagesviewlet
  [sgeulette]

- Some improvements: contact add width, also validateur in assigned user, changed default position types,
  actions panel transition configuration, corrected listing, removed adding mainfile from menu,
  colorized collection results, removed grok, improved assigned user warning, front page text,
  set undo visible, improved state colorization, changed configlet and view permissions, added reorder on mail types,
  added link to plonegroup-organization, improved localroles config column width, ckeditor configuration,
  original mail date requirement option, revert to previous version only for manager
  [sgeulette]


0.3.1 (2015-06-03)
------------------

- Add an optional condition on propose_to_agent transition to check assigned_user completion before proposing mail to agent
  [sgeulette]

- On created collection, add locked icon and auto-refresh
  [sgeulette]

- Add "close" transition from "proposed_to_agent" (bypass "in_treatment")
  [sgeulette]

- Add more relevant columns in collections
  [sgeulette]

- Use collective.compoundcriterion and collective.behavior.talcondition
  [sgeulette]

- Use imio.history
  [sgeulette]

- Use imio.actionspanel
  [sgeulette]

- Move collections
  [sgeulette]

- Begin collective.task integration
  [sgeulette]

- Set color by state
  [sgeulette]

- Activate locking on incomingmail
  [sgeulette]

- Protect some incomingmail attributes edition by a permission
  [sgeulette, anuyens]

0.3 (2015-02-25)
----------------

- Upgrade step
  [sgeulette]

- Corrected listing view.
  [sgeulette]

- Remove portlet methods memoize.
  [sgeulette]

- Updated translations, configuration, tests.
  [sgeulette]

- Use now dexterity.localrolesfield in schema.
  [sgeulette]

- Added scan fields.
  [sgeulette]

- Use dmsdocument-edit view (file preview in modification).
  [sgeulette]


0.2 (2014-02-14)
----------------

- Added documentviewer configuration
  [sgeulette]

- Added topics
  [sgeulette]

- Added internal application workflow
  [sgeulette]

- Upgrade step
  [sgeulette]

- Added general manager role, encodeurs group
  [sgeulette]

- Updated treating_groups and recipient_groups configuration
  [sgeulette]

- Added incoming mail workflow for localrolefield
  [sgeulette]


0.1
---
- DmsIncomingMail overrides, adding field
  [sgeulette]
- Site customization
  [sgeulette]
- Basic data
  [sgeulette]
- Tests
  [sgeulette]
- Added basic workflow
  [sgeulette]
- Add settings form
  [sgeulette]
- Updated internal_reference_no metadata
  [sgeulette]
- Show treating_groups again but patch set method to avoid setting local roles
  [sgeulette]
