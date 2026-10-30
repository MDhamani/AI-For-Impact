# iFiller findings (live tests, 2026-10-30)

Source of truth for how the Allen County petition form works under the hood. Feeds ADR-001 (field catalog + position match).

## The form
- County page: https://www.allencounty.in.gov/1082/Divorce -> "Petition with children"
- Form URL: https://eforms.acfw.net/iFiller/iFiller.jsp?fref=9ff2e687a5f004baae565883a5517f6f
- Title in form definition: "Divorce C NA" (likely Children, No Agreement). 5 pages. Page size 850 x 1100.
- Page 1 = Appearance by Self-Represented Person (23 fields). Pages 2-5 not yet catalogued.
- Vendor: Formatta (Java package com.formatta.bbfiller in RPC payloads). Client is GWT (Google Web Toolkit).
- Response headers: X-Frame-Options SAMEORIGIN; no Content-Security-Policy.

## Page DOM (what the widget can read at runtime)
- Each field = an absolutely positioned <div> whose style holds the field box (left/top/width/height),
  containing a 1px hidden <input role="presentation"> (focus proxy).
  Select with: document.querySelectorAll('input[role=presentation]') -> .parentElement.style
- One floating editor: input.gwt-TextBox inside a positioned div. It moves to the clicked field.
  Verified: clicking Caption1 moved editor parent to left:282 top:772 (catalog box 283,772).
- Current page: #select-page value. Built-in tooltip text: #iFiller-bubbleTip.
- None of these carry user answers -> safe to read (D3).

## Form definition (formService, GWT-RPC)
- POST https://eforms.acfw.net/iFiller/BrowserBasedFiller/formService
- First call on load returns FormInfo (blank definition). Later calls return FormStateChanges.
- PRIVACY: FormStateChanges after typing DID include the typed value (dummy "ZZTEST" for Caption1),
  and iFiller sends a FieldValueUpdate to its server on every edit. => never read these at runtime (ADR-001).
- GWT-RPC payload: read the int array; the trailing string table is 1-indexed.
- Per-field tuple observed (EditBoxInfo), in payload order:
  `..., 12(EditBoxInfo), <nameIdx>, 10(String), y1, 1, tabOrder, x2, <nameIdx>, x1, <tooltipIdx>, y2, ...`
  Example Petitioner: y1=149, tabOrder=1, x2=374, x1=74, tooltip="" , y2=170
  Page box = left x1+98, top y1+64, width ~ x2-x1-6, height ~ y2-y1-4  (offsets recorded, don't hard-code)
- Tooltips present on page 1: EditBox17 (case number): "The Clerk of the Courts will assign you a case number upon filing."
  MailName (certificate of service): "Please read section on How to Obtain Proper Service."
- Masks: Phone1 "###-###-####", CaseNo* "AAAAA-AAAA-AA-AAAAAA".

## Page 1 field -> page box (decoded from FormInfo, cross-checked against the DOM)
| Tab | Field | left | top | Notes |
|---|---|---|---|---|
| 0 | EditBox17 | 600 | 146 | Case number; tooltip "Clerk will assign..." |
| 1 | Petitioner | 172 | 213 | |
| 2 | Respondent | 172 | 282 | |
| 3 | NameIs | 303 | 417 | "My name is" |
| 4 | AddressIs | 279 | 460 | |
| 5 | CSZ | 323 | 489 | City, State, Zip |
| 6 | Phone1 | 358 | 517 | mask ###-###-#### |
| 7 | Email | 358 | 545 | |
| 8 | CheckBox1 | 171 | 629 | Attorney General confidential address |
| 9 | CBRelatedCaseYes | 371 | 720 | checkbox |
| 10 | CBRelatedCaseNo | 436 | 720 | checkbox |
| 11 | Caption1 | 283 | 772 | related case caption |
| 12 | CaseNo1 | 602 | 773 | related case number, mask |
| 13 | Caption2 | 284 | 802 | |
| 14 | CaseNo2 | 602 | 802 | |
| 15 | Caption3 | 283 | 834 | |
| 16 | CaseNo3 | 602 | 834 | |
| 17 | MailName | 644 | 970 | certificate of service; tooltip "How to Obtain Proper Service" |
| 18 | MailAddress | 176 | 1034 | |
| 19 | MailDay | 754 | 1032 | |
| 20 | MailMonth | 178 | 1066 | |
| 21 | MailYear | 456 | 1063 | |
| 22 | Button3 | 752 | 1117 | "Page Next" button |

Tab numbers are the tab order from the payload; every row was decoded from FormInfo and matched to its DOM click target on 2026-10-30.

## Raw page-1 FormInfo response (blank form, captured 2026-10-30)
```
//OK[49,0,1,-46,-22,-48,-44,-10,-40,-14,-30,-16,-28,-20,-32,-52,-36,-12,-8,-26,-18,-24,-34,-38,-50,-42,23,48,5,656,1,10,378,46,338,5,678,0,5,0,0,5,0,1,5,47,18,46,10,149,1,1,374,45,74,5,170,0,5,1,0,5,0,1,0,15,14,0,5,0,0,13,12,45,10,1002,1,20,325,44,80,5,1019,0,5,1,0,5,0,1,0,15,14,0,5,0,0,13,12,44,10,1053,1,22,754,41,654,5,1083,43,42,41,10,968,1,19,697,40,656,5,985,0,5,1,0,5,0,1,0,15,14,0,5,0,0,13,12,40,10,82,1,0,747,38,502,39,103,0,5,1,0,5,0,1,0,28,14,0,20,20,0,13,12,38,10,906,1,17,745,36,546,37,923,0,5,1,0,5,0,1,0,15,14,0,5,0,0,13,12,36,10,218,1,2,374,35,74,5,239,0,5,1,0,5,0,1,0,15,14,0,5,0,0,13,12,35,10,656,1,9,325,33,273,5,678,0,5,0,0,5,0,1,5,34,18,33,10,353,1,3,477,32,205,5,374,0,5,1,0,5,0,1,0,15,14,0,5,0,0,13,12,32,10,708,1,11,390,31,185,5,725,0,5,1,0,5,0,1,0,15,14,0,5,0,0,13,12,31,10,770,1,15,390,30,185,5,787,0,5,1,0,5,0,1,0,15,14,0,5,0,0,13,12,30,10,738,1,13,391,29,186,5,755,0,5,1,0,5,0,1,0,15,14,0,5,0,0,13,12,29,10,453,1,6,773,26,260,5,474,0,5,1,0,5,0,1,0,28,14,0,27,0,0,13,12,26,10,396,1,4,770,25,181,5,417,0,5,1,0,5,0,1,0,15,14,0,5,0,0,13,12,25,10,999,1,21,402,24,358,5,1016,0,5,1,0,5,0,1,0,15,14,0,5,0,0,13,12,24,10,709,1,12,709,23,504,5,726,0,5,1,0,5,0,1,0,15,14,0,20,0,0,13,12,23,10,425,1,5,769,22,225,5,446,0,5,1,0,5,0,1,0,15,14,0,5,0,0,13,12,22,10,738,1,14,709,21,504,5,755,0,5,1,0,5,0,1,0,15,14,0,20,0,0,13,12,21,10,770,1,16,709,19,504,5,787,0,5,1,0,5,0,1,0,15,14,0,20,0,0,13,12,19,10,565,1,8,93,17,73,5,589,0,5,0,0,5,0,1,5,5,18,17,10,970,1,18,606,16,78,5,987,0,5,1,0,5,0,1,0,15,14,0,5,0,0,13,12,16,10,481,1,7,773,11,260,5,502,0,5,1,0,5,0,1,0,15,14,0,5,0,0,13,12,11,10,23,9,1,0,22,1,0,9,8,7,5,850,1100,5,0,6,5,0,4,0,3,2,1,0,1,["com.formatta.bbfiller.client.rpc.data.FormInfo/3121259379","NjUb4X8hnkjkCQAKHz2f","com.formatta.bbfiller.client.rpc.data.FormProperties/3285334022","java.util.HashSet/3273092938","","[Ljava.lang.String;/2600011424","Divorce C NA","com.formatta.bbfiller.client.rpc.data.FormPageInfo/1168715255","java.util.HashMap/1797211028","java.lang.String/2004016611","Email","com.formatta.bbfiller.client.rpc.data.EditBoxInfo/457844542","None"," ","Not used","MailAddress","CheckBox1","com.formatta.bbfiller.client.rpc.data.CheckBoxInfo/590086820","CaseNo3","AAAAA-AAAA-AA-AAAAAA","CaseNo2","CSZ","CaseNo1","MailYear","AddressIs","Phone1","###-###-####","Mask","Caption2","Caption3","Caption1","NameIs","CBRelatedCaseYes","Yes","Respondent","MailName","Please read section on How to Obtain Proper Service.","EditBox17","The Clerk of the Courts will assign you a case number upon filing.","MailDay","Button3","com.formatta.bbfiller.client.rpc.data.ButtonInfo/4169570165","Page Next","MailMonth","Petitioner","CBRelatedCaseNo","No","java.util.ArrayList/4159755760","MM/dd/yyyy HH:mm:ss z"],0,7]
```

## Testing etiquette on the live form
- Dummy text only (e.g. "ZZTEST"), never submit, never click Submit/Attach/Certificate.
- iFiller saves edits server-side per session; a fresh page load = new session, blank form.
- Avoid the Reset button (may raise a confirm dialog).
