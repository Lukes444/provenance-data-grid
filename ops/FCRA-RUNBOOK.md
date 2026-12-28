# FCRA runbook: employment screening service (Mike handles disputes)

Mike's decisions, Dec 27, 2026:
- PDG runs an FCRA-compliant employment screening service.
- Mike answers consumer requests and disputes.
- No paid state registrations, so Maine and California employers and positions are not served.
- The CRA phone is (603) 926-0123, Mike's answering service.

**Legal basis:** `docs/research/2026-12-27-fcra-analysis.md`, local copy, checked by Quality and Risk.

**Code:**
- `services/employment/` (router, matching)
- `core/fcra_store.py`
- `scripts/fcra_admin.py`

**Data:** `data/fcra.db` on OVH. People's identifiers and reports are encrypted with `FCRA_DATA_KEY` in `/main/fleet/.env`.
- Losing that key makes the reports unreadable.
- Keep a copy of **that one key** in Mike's password manager. Don't copy the whole `.env` anywhere.
- A second copy is in the local fleet `.env` on Mike's workstation.

**Running the commands:** all run on OVH. `ssh ubuntu@15.204.206.92`, `cd /main/fleet`, then `.venv/bin/python scripts/fcra_admin.py ...`. A fleet Claude session can run them for Mike.

## 1. Employer accounts (15 U.S.C. 1681e(a))
Every application waits as `pending`. List them with `fcra_admin.py accounts pending`. The automatic checks are listed with each one: NPPES organization, name and state agree, not on an exclusion list, not ME or CA. Before approving:
1. **Look up the NPI** at https://npiregistry.cms.hhs.gov. Call the organization at the phone number listed there, not the number in the application, and confirm that the contact person works there and asked for the account. Or email the contact at an address on the organization's own website domain.
2. **Check the state business registry:** the organization is active and the name and address agree.
3. **Decide:** `fcra_admin.py approve ID "called NPPES number <date>, spoke to <name>; SOS active"`, or `reject ID "why"`. Then email the contact.
4. **Suspend misuse:** suspend any account that misuses reports with `suspend ID "why"`.
5. **Monthly re-certification:** run `fcra_admin.py recert-due`. Remind those employers to renew at POST `/employment/account/recertify`. Orders are refused once certifications are a year old.

## 2. Where consumer requests arrive
- Email to support@neprovenance.com, subject "FCRA request". The /consumer page points there.
- Mail to 428 Lafayette Rd., Suite 101, Hampton, NH 03842.
- Phone to (603) 926-0123.

**Log every request the day it arrives:** `fcra_admin.py log-request dispute "Full Name" 1980-04-12 "email or address" "what they say is wrong"`. Use `disclosure` for a file request. The due date is 21 days, Maine's limit; the federal limit is 30 (1681i(a)(1)). Check `fcra_admin.py requests` weekly.

**Identity (1681h(a)(1)):** name, date of birth and address must fit. Answer only to the address or email given. Ask for more if anything doesn't fit.

## 3. File disclosure (15 U.S.C. 1681g)
1. **Find every report:** `fcra_admin.py find LASTNAME DOB FIRSTNAME`. It searches by date of birth and compares names, so a changed surname still shows. It lists each report with its date, the employer's name and address, and the result.
   The search is deliberately broad. **Check that each listed report is really this person** (name and the other identifiers on the report) before sending it, and leave out any that isn't.
2. **Run a fresh screen as of today,** because the file includes what we would report now. A fleet session can call `services.employment.matching.screen_person` with their identifiers.
3. **Send free of charge:**
   - all information in their file;
   - the sources (the government lists named in each record);
   - every employer that got a report in the last 2 years, with its address and phone;
   - the Summary of Rights: https://pdg.neprovenance.com/static/fcra/summary-of-rights.pdf
4. **Close it:** `fcra_admin.py close REQ_ID "disclosure sent <date> by <email/mail>"`.

## 4. Dispute (15 U.S.C. 1681i)
1. **Log it.** It is free of charge. If it is frivolous (no information to work with), say so within 5 business days and say what is needed (1681i(a)(3)).
2. **Re-check each disputed record against the official source** on the day of the dispute:
   - OIG LEIE: exclusions.oig.hhs.gov (OIG checks the SSN there);
   - SAM.gov;
   - the state list's official page (URL on /methodology);
   - OFAC: sanctionssearch.ofac.treas.gov.

   `fcra_admin.py report REPORT_ID` shows each record with its `record_key`.
3. **Delete what doesn't hold up:** if the record is not on the current list, an identifier doesn't agree, or it can't be verified, delete it so it is never reported again for this person: `fcra_admin.py suppress FIRST LAST DOB RECORD_KEY "dispute REQ_ID: not on current list"` (1681i(a)(5)(A), (C)). Later screens skip it.
4. **Reinsertion:** if a deleted record is ever reinstated as verified, tell the person in writing within 5 business days (1681i(a)(5)(B)).
5. **Send the result** in writing within the due date (1681i(a)(6)):
   - the outcome;
   - a copy of the corrected file if anything changed;
   - a description of how the reinvestigation was done, including the source's name, address and phone if available, if they ask; send it within 15 days of their asking (1681i(a)(7));
   - their right to add a statement of dispute (1681i(b));
   - their right to have us notify the employers (1681i(d)).
6. **Their statement:** if they send one, record it with `fcra_admin.py statement FIRST LAST DOB "text"`. It is printed on every later report about them (1681i(c)).
7. **Notify employers:** if they ask, send the correction to every employer that got a report in the last 2 years (`find` lists them).
8. **Close it:** `fcra_admin.py close REQ_ID "outcome"`.

## 5. Strict procedures and accuracy (1681e(b), 1681k)
- **Matching:** a record is reported only when it is confirmed by name plus date of birth, NPI, or license number and state, with no conflicting identifier. Name-only hits are never reported.
- **Current lists:** every list is the latest official version, replaced whole.
  - Orders are refused (HTTP 503, nothing charged) when OFAC or LEIE hasn't been checked against its source in 2 days, the LEIE file is over 45 days old, or the exclusions database is missing.
  - A state, SAM or CMS list that hasn't refreshed in 3 days is left out of the screen, and each report names it as NOT CHECKED. The service stays open.
  - Fix the refresh, don't bypass it. The SAM.gov key expires around Feb 18, 2027: renew it, or SAM.gov drops out of reports.
- **Ended records:** a record with a published end, expiry or reinstatement date in the past is never reported.

## 6. Housekeeping
- Reports older than 5 years are deleted by cron on the 1st of each month: `fcra_admin.py purge`. The line is in the ubuntu crontab on OVH.
- The service is open only when `FCRA_DATA_KEY` and `CRA_PHONE` are set and `FCRA_SERVICE_OPEN=1` in `/main/fleet/.env`, then `sudo systemctl restart fleet`. Set it only after Quality and Risk passes the build.
