# FCRA runbook: employment screening service (Mike handles disputes)

Decided by Mike, Dec 28, 2026: PDG runs an FCRA-compliant employment screening service; Mike answers consumer requests and disputes; no paid state registrations (so Maine and California employers are not served).

Legal basis: `docs/research/2026-12-27-fcra-analysis.md` (checked by Quality and Risk, Dec 28).
Code: `services/employment/`, `core/fcra_store.py`, `scripts/fcra_admin.py`. Data: `data/fcra.db` on OVH (reports encrypted with `FCRA_DATA_KEY` in `.env`; losing that key makes the reports unreadable, so a copy of `.env` must be kept somewhere safe).

All commands run on OVH: `ssh ubuntu@15.204.206.92`, `cd /main/fleet`, `.venv/bin/python scripts/fcra_admin.py ...`. A fleet Claude session can run them for Mike.

## Where requests arrive
- Email to support@neprovenance.com, subject "FCRA request". The /consumer page tells people to write there.
- Mail to 428 Lafayette Rd., Suite 101, Hampton, NH 03842.
- Phone (CRA_PHONE in `.env`).

**Log every request the day it arrives:** `fcra_admin.py log-request dispute "Full Name" 1980-04-12 "email or address" "what they say is wrong"`. This sets the due date at 21 days (Maine's limit; the federal one is 30, 15 U.S.C. 1681i(a)(1)). Check `fcra_admin.py requests` weekly.

## File disclosure (15 U.S.C. 1681g)
1. Confirm identity (1681h(a)(1)): name, date of birth and address must match what they give; answer only to the address or email they gave. Ask for more if anything doesn't fit.
2. `fcra_admin.py find LASTNAME DOB`. This lists every report on them: date, employer (name and address) and result.
3. Send them free of charge:
   - all information in their file;
   - the sources (the government lists named in each record);
   - every employer that got a report in the last 2 years;
   - the Summary of Rights PDF (https://pdg.neprovenance.com/static/fcra/summary-of-rights.pdf).
4. `fcra_admin.py close REQ_ID "disclosure sent <date> by <email/mail>"`.

## Dispute (15 U.S.C. 1681i)
1. Log it. Free of charge.
2. Check each disputed record against the official source on the day of the dispute:
   - OIG LEIE: exclusions.oig.hhs.gov; the SSN check there is done by OIG.
   - SAM.gov.
   - The state list's official page (URL on /methodology).
   - OFAC: sanctionssearch.ofac.treas.gov.
3. If the record is not on the current list, or the identifier that confirmed it doesn't agree, or it can't be verified, then it is **deleted**. Note it in the request's outcome. The report log keeps the original for the record.
4. Tell the person the result within the due date, in writing. Include:
   - the outcome and a copy of the corrected file if anything changed;
   - their right to add a statement (1681i(b));
   - that on request we will tell every employer who got a report on them in the last 2 years (1681i(d)).
5. If the person asks, send the correction to those employers (`find` gives the list).
6. If the dispute is frivolous (no information to investigate), tell them so within 5 business days, with what is needed (1681i(a)(3)).
7. `fcra_admin.py close REQ_ID "outcome"`.

## Employer accounts (15 U.S.C. 1681e(a))
- An application is opened automatically only when all of these hold:
  - the key was bought by credit pack, not a free trial;
  - the organization NPI is active in NPPES as an organization;
  - the name and state match NPPES;
  - the organization is not on an exclusion list;
  - the employer is not in Maine or California.

  Anything else waits as `pending`.
- `fcra_admin.py accounts pending`. Check the business (its website, its state registry, or a phone call to the number in NPPES), then `approve ID "why"` or `reject ID "why"` and email the contact.
- Suspend an account that misuses reports: `suspend ID "why"`.

## Housekeeping
- Reports older than 5 years: `fcra_admin.py purge` (cron on OVH, monthly).
- The service stays closed (HTTP 503) until both `FCRA_DATA_KEY` and `CRA_PHONE` are set in `/main/fleet/.env`.
