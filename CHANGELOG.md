# Changelog

Every version of the Portal, newest first. The version number shows in the app's avatar menu.

- **Website only**: the website updates by itself after the push. Nothing else to do.
- **Backend redeploy needed**: also redeploy the backend on Render after the push, or the new parts won't work.

Releases are numbered `MAJOR.MINOR.PATCH`: a new feature raises the middle number (2.6 → 2.7), a fix or small change raises the last (2.7.1 → 2.7.2).

## v2.22.0 — 2026-12-26

Backend redeploy needed

- Users: "Mark as left" closes an account (signed out on every device, no more phone alerts) and hands the customers to another MR or to the office. History keeps the name. "Bring back" reopens it with a new password.
- Hand over customers in one step: everyone under one MR, everyone held by the office, or just the ticked ones. The new MR gets one alert. The Dashboard shows customers that have no MR.
- Changing a customer's MR now moves only pending bills; paid bills stay with the earlier MR (choose "All bills" to move them too). Uploading an old Tally month again no longer changes that.
- A paid bill that reopens (undo, reversal) goes to the customer's current MR. The new MR can open the customer's older bills (view only), and "Losing" uses the full order history.
- A handover can't create a month trophy for either MR.
- "Unassigned" now reads "Office". Delete user moved into the ⋯ menu.

## v2.21.1 — 2026-12-21

Website only

- MR Home, "Needs your attention": removed the call and WhatsApp buttons from the Overdue and Losing rows. Tapping a row still opens the customer, where they remain.

## v2.21.0 — 2026-12-20

Website only

- MR app on phone: the bottom tabs (Home · Customers · Invoices) are now a floating frosted-glass pill, with an emerald highlight that slides to the tab you tap and a small vibration on Android.
- The back-to-top button and the Collect bar sit just above the new tab bar; pages leave room so the last card isn't hidden.

## v2.20.1 — 2026-12-19

Website only

- Laptop lists: the "Showing 1–50 …" footer no longer jumps up at the end of the list; it stays at the bottom of the screen all the way down.

## v2.20.0 — 2026-12-14

Backend redeploy needed

- Collections: new Bill date column (after Invoice) and a Bill date filter next to the date filter. Both filters work together; the Collected total, entry count and export follow them.
- Collections: the date filter, chip and column now say "Collection date" instead of "Collected".
- Phone cards show the bill date on their own line; Excel and PDF exports have a Bill date column.
- Filter bars: the search box can shrink a little so all filters fit on one row.

## v2.19.0 — 2026-12-14

Website only

- New date picker on every date filter (Invoices, Collections, Dashboard, ledgers, MR Performance, Insights, Audit log, MR pages): quick ranges on the side (chips on phones), From / To boxes you can tap or type in (1/4/26), and one calendar that shades the range as you go.
- Tap the calendar header to zoom out: months of the financial year (Apr–Mar, with Q1–Q4), then financial years. Tapping a month, quarter or FY picks the whole of it; a second tap makes a range.
- New quick ranges: This quarter, This FY, Last FY (Admin). Quick ranges apply at once; picked dates apply on Apply.
- Replaces the old month grid and the "Pick a day or dates" link.

## v2.18.8 — 2026-12-07

Website only

- Phones: the slide-out menu now covers the pinned section chips (Overview / Recent collections / Needs attention), the side dots and the back-to-top button, instead of those showing on top of it.

## v2.18.7 — 2026-12-07

Website only

- Dashboard on phones: Recent collections are grouped under a clear day band (like the Audit log), so the last payment of a day no longer leaves a loose gap before the next date.

## v2.18.6 — 2026-12-04

Website only

- Top bar search stays centred at every laptop screen size (it used to drift right on big screens), and grows a little on large monitors (340–520 px). Phones unchanged.

## v2.18.5 — 2026-12-04

Website only

- Phone numbers from contacts: a contacts icon inside every customer phone box (Add / Edit phone, Add / Edit customer, Add invoice), on phones.
  - Android: tap it, pick a contact, and the number fills in (pick which one if the contact has several). Only the picked contact is shared.
  - iPhone: Apple doesn't let websites open contacts, so the icon pastes a number copied from Contacts.
  - Numbers are cleaned (+91, spaces and dashes removed; a leading 0 area code is kept). Laptops type as before.

## v2.18.4 — 2026-12-04

Website only

- Removed the greeting line "Steady hands, strong results."

## v2.18.3 — 2026-12-04

Website only

- Ticking cards on phone works as before v2.18 again: cards keep their size and Collect stays in place, greyed out (call and WhatsApp stay too).

## v2.18.2 — 2026-12-04

Website only

- Admin font back to IBM Plex Sans (solid, even numbers), now with lighter bold so it doesn't feel heavy. MRs keep Lexend.

## v2.18.1 — 2026-12-04

Website only

- Ticking cards on phone: each card's own buttons (Collect, call) step aside while ticking, so there's no empty gap; collect from the bottom bar.
- Hover tooltips no longer pop up on phones (they stay on laptop).
- More ALL-CAPS names shown in normal case: the customer panel title and the customer line on invoice cards.

## v2.18.0 — 2026-12-04

Website only

- Fonts by role: Admin uses Inter (clean, even numbers), MRs use Lexend (extra readable outdoors). Bold text is drawn a step lighter, so screens feel calmer. Invoice numbers stay in the typewriter font.
- Customer names that arrive in ALL CAPS from Tally show in normal case ("Manal Pharma Care"). Display only: data, search and exports keep the original.
- Premium finish: main buttons have a soft gradient and glow; light badges have a fine outline (light mode).
- Ticked cards: one clear signal (emerald border, solid tick, faint tint); each card's Collect is hidden while ticking (collect from the bottom bar).
- Numbers: every digit the same width so amounts line up; the MR Pending figure counts up with a lighter ₹.
- A short vibration when ticking an invoice and when a payment is recorded (Android phones).
- Lists show shimmering placeholder rows while loading instead of a spinner.

## v2.17.3 — 2026-12-04

Website only

- One modern emerald green across the app, replacing the dull ink green: buttons, ticks, active menu, tabs, collected amounts, bars, charts and badges. Deep emerald text in light mode, bright mint in dark mode. Mascots and celebrations keep their own colours.

## v2.17.2 — 2026-12-04

Website only

- Dark mode: filled green buttons (Collect, Collect all, the bottom Collect bar) and the logo use a deeper green, so their white text reads clearly.
- Ticked cards (phone): a 2px bright green border, a light green tint and a bigger tick, so it's clear what's selected even in sunlight, in light and dark mode.

## v2.17.1 — 2026-12-04

Website only

- Dark mode: green bars, green cards (like the MR Pending card) and buttons are deep green again; only green text (amounts, links, active menu) is lighter so it stays readable. "See pending invoices" and the avatar letter are readable again.
- Sunset banner: soft, low hills along the whole bottom edge instead of a block starting halfway.

## v2.17.0 — 2026-12-04

Website only

- New look, "Calm ledger": light mode is a warm paper page with paper-white cards and thin warm borders, and one deep ink green for buttons, the active menu and collected amounts. Dark mode is a cool slate with soft borders and lighter greens so amounts stay readable.
- The top bar is now light (was dark green), with a thin line under it. The window strip and phone status bar match.
- Greeting banner sky follows the clock: sunrise (morning), blue sky (afternoon), sunset over hills (5–7pm), moon and stars (night).
- Invoice numbers in a typewriter font in the main lists and cards. MR screens get the new colours only; nothing else changes for them.

## v2.16.0 — 2026-12-04

Backend redeploy needed

- Credit period is now **30 days** for doctors, chemists, hospitals and others, and **45 days** for distributors (was 40 and 60). Overdue amounts, lists, reminders, exports, colours (amber 10 days before due), Customers to watch and the MR screens all follow it. Bills aged 30–39 days (45–59 for distributors) become overdue right away.
- Insights "Money owed by age" bands: under 30, 30–60, 60–90, over 90 days.
- "Paid on time" for a cleared month now means paid within 30 days.

## v2.15.1 — 2026-12-04

Website only

- Order rhythm box: the days since the last order (e.g. "38d") now sit over the whole gap in grey, and the yellow (or blue) part gets its own label, e.g. "15d late", so it's clear which number is which.

## v2.15.0 — 2026-12-04

Website only

- Hover a customer's name in Invoices or Collections (laptop) to see a small card: type · MR · area, owed now, overdue, usual buying, last order, paid on time and phone. Loaded once per customer.
- Hover a bill's age ("58 days") to see why it is coloured: its credit period and how many days are left or past.

## v2.14.0 — 2026-12-04

Website only

- One hover and click feel across the app: clickable rows, cards and list items get a soft green tint on hover (laptop) and a firmer tint when pressed (laptop and phone), with a focus ring for the keyboard. Clickable table rows tint the whole row, including the pinned action column. Hover never sticks after a tap on phones.
- Every ⋯ button shows "More actions" on hover. Tooltips on the period arrows, Clear selection and Back to top.
- Hover details: Audit log times show the full date and time; Customers to watch shows each order's date and amount on the rhythm dots, and the oldest bill and credit on the credit bar.
- Dark mode hover is clearer.

## v2.13.1 — 2026-12-04

Backend redeploy needed

- Customers to watch judges every customer only on their own orders. Similar customers' gap is no longer borrowed.
- 4+ orders: their usual gap. 2–3 orders: their longest gap so far (at least 14 days), with a grey "Few orders" tag.
- Simpler flags for everyone: **Due** 3 days past the expected date, **Late** a week past (or half their gap, if longer).
- New **Others** chip (not in All or the totals): **Stopped** (quiet 3× their gap or 90+ days), **Small buyer** (under ₹2,000 a month), **One order** (single order, 30+ days ago). Biggest money first.

## v2.13.0 — 2026-12-04

Backend redeploy needed

- Insights › Customers to watch is rebuilt around two lists: **Not ordering** and **Overdue**, with totals on top.
- Not ordering compares each customer with their own rhythm: the usual gap (median, recent gaps count more), due (blue) then late (amber). Small top-ups don't count as ordering again; a big order soon after means they stocked up, so the next order is expected later. Irregular buyers read "usually within N days". With only 2 orders, similar customers' gap is used. Lost and very small customers aren't listed.
- Each row: a bold reason with one line of detail, an order rhythm strip (last 6 orders and today) or a credit bar for overdue, and the money at stake. Sorted by money × how late.
- Tap the rhythm strip to see every order of the last 6 months in a wide box (a sheet on phones).
- Buying less, Growing and New are no longer shown here for now. The MR screens and the customer panel keep their current rules.

## v2.12.1 — 2026-12-02

Backend redeploy needed

- Removed the trial Customer health AI back-test (v2.12.0) for now: the app is back to how it was in v2.11.0. Kept in history to bring back later
- The empty back-test table stays in the database; it isn't used

## v2.12.0 — 2026-12-02

Backend redeploy needed

- Trial, Admins only: **Customer health · AI back-test** card at the bottom of Insights. Pick a past day; Gemini judges customers as they looked then, and the result shows what really happened after it, next to today's follow-up rules (caught, missed, false alarms), with an Excel report
- Read-only: nothing changes for customers, MRs or any list. Gemini gets a customer code and numbers only, never names, phones or GSTIN
- Safety: numbers in AI text are checked against the facts, safety floors, score always inside its band, retries and fallback models (GEMINI_MODEL, then GEMINI_FALLBACK_MODELS), cost cap per run, one run at a time
- Render settings used: GEMINI_API_KEY, GEMINI_MODEL (suggested: gemini-3.5-flash-lite)

## v2.11.0 — 2026-12-01

Backend redeploy needed

- Admin only: **Change date** on a collection (⋯ on Collections, the invoice history and the Insights payment-mode panel). Any day from the bill date up to today, with a reason; the time of day, amount, mode and who collected stay
- A "Collect from customer" payment (several bills) moves together; reversed or partly reversed collections can't be moved
- Invoice history: the collection shows "Date changed from …" plus its own step (who, when, old → new date, reason)
- Audit log: date changes show, and payment mode changes now show too (they were recorded but hidden)
- MRs can't change dates (the server refuses them)

## v2.10.2 — 2026-11-30

Website only

- Laptop: the app window's thin top strip is plain grey again (dark grey in dark mode), so only the top bar with search and bell is green. Close and reopen the app once to see it
- Phone: the status bar (time, battery) stays green

## v2.10.1 — 2026-11-30

Website only

- Laptop: the list footer ("Showing 1–50 of …", rows per page, page numbers) stays at the bottom of the screen while rows scroll; at the end of the list it sits in its normal place
- The "selected · Collect" bar sits just above it, so they never overlap

## v2.10.0 — 2026-11-30

Website only

- Rows per page on every list (bottom, next to the page numbers): pick 25 / 50 / 100, or type any number from 5 to 100 and press Enter
- Remembered per list, like the filters; changing it goes back to page 1
- Invoices, Customers (and the customer panel), Collections, Import & mapping, Audit log, and the MR's Invoices, Customers and Collections

## v2.9.2 — 2026-11-30

Website only

- Import & mapping (laptop): "Customer to MR assignment" with All MRs and Search stays fixed under the upload box, with the column names; only the rows scroll
- Import result: one line in the upload box; conflicts and row issues open with "See details"
- Audit log (laptop and phone): the day label (Today, Yesterday, 28 Nov…) stays visible while you scroll that day; the next day takes its place

## v2.9.1 — 2026-11-30

Website only

- Laptop: fixed headers on Import & mapping, Users, Audit log (both views) and MR performance, like the main lists
  - Import & mapping: title and upload box stay at the top; the import result shows just below, so long conflict lists scroll
  - Audit log › Deleted: totals and count sit above the filters, which join the list

## v2.9.0 — 2026-11-30

Website only

- Laptop: fixed headers on more screens, like the main lists
  - Dashboard: greeting banner and filters stay at the top while the rest scrolls
  - Insights: title, period, filters and the "Overview ›" line stay at the top
  - Insights side panel: title, totals, filters and column names stay; only the rows scroll (customer view: the name row stays)
  - Customer side panel: name, phone, Invoiced / Collected / Pending, search, filters and column names stay; only the invoices scroll
- Jumping to a section lands just below the fixed header

## v2.8.4 — 2026-11-30

Website only

- Bell popup (Admin and MR): long customer names end in "…" instead of pushing the list sideways; customer on top, amount on the right (green in, orange for reversals), details and time below
- Dark mode: the app window's title bar is the dark green too, from the moment the app opens

## v2.8.3 — 2026-11-30

Website only

- The installed app's window title bar (and the phone status bar) now uses the same green as the app's top bar, so they read as one bar. Close and reopen the app once to see it

## v2.8.2 — 2026-11-30

Website only

- Invoices, Customers and Collections (laptop): no white band. The title sits on the grey page, and search and filters are the top of the list's white card
- Title, filters and column names stay fixed while the rows scroll, with a soft shadow under them

## v2.8.1 — 2026-11-30

Website only

- Top bar is now a dark green brand bar (modern ERP style), on laptop and phone, light and dark
- Invoices, Customers and Collections: filters sit as a clean row inside the white title band, and the column names get a soft grey strip

## v2.8.0 — 2026-11-30

Backend redeploy needed

- Collected now means money that stayed: a reversed (bounced) payment is never counted, in any week, and its reversal isn't subtracted either
- Same rule on Dashboard, Insights, Collections, the Collections export and the Monday summary, so the numbers match everywhere
- Reversed payments and their reversals stay listed, greyed and marked "Not counted"

## v2.7.5 — 2026-11-29

No redeploy needed

- Release automation fixed: one tag GitHub refuses no longer stops the Release page

## v2.7.4 — 2026-11-29

No redeploy needed

- GitHub now makes the version tags and the Release page by itself on every push

## v2.7.3 — 2026-11-29

No redeploy needed

- README rewritten as an owner's guide; this changelog added
- Every version tagged on GitHub; each new version gets its own Release page
- Old unused `frontend/` folder removed (the app lives in `vite-project/`)

## v2.7.2 — 2026-11-29

Backend redeploy needed

- Losing includes customers with 1-2 bills after 30 days
- Recent customers per login
- All clear tile
- Overdue days red

## v2.7.1 — 2026-11-29

Website only

- MR overdue rows show bill age in days
- Losing tile says Tap to see who

## v2.7.0 — 2026-11-29

Backend redeploy needed

- MR Home 'Needs your attention' (Overdue / Losing)
- Search opens the customer side panel

## v2.6.5 — 2026-11-27

Website only

- White band no longer covers the column names when pinned

## v2.6.4 — 2026-11-27

Website only

- Header band edge to edge
- Table columns start under it and never move

## v2.6.3 — 2026-11-27

Website only

- List page headers no longer jump on scroll
- White header band

## v2.6.2 — 2026-11-27

Backend redeploy needed

- Alert other Admins when an Admin records or reverses
- Escape typed text in PDFs

## v2.6.1 — 2026-11-27

Website only

- Admin back to the customer side panel
- Customer page for MR only

## v2.6.0 — 2026-11-27

Backend redeploy needed

- Top-bar search and customer page

## v2.5.0 — 2026-11-27

Website only

- Remembered filters, Undo instead of confirm, consistent title bar

## v2.4.0 — 2026-11-27

Backend redeploy needed

- Clearer Insights, and Excel/PDF exports with filters

## v2.3.1 — 2026-11-26

Website only

- Margin calculator shows the total discount

## v2.3.0 — 2026-11-26

Backend redeploy needed

- Margin calculator for Admins

## v2.2.2 — 2026-11-24

Website only

- Content Security Policy for the website, fonts bundled

## v2.2.1 — 2026-11-23

Backend redeploy needed

- Overdue filter with "more than N days" on Insights, Invoices, MR Invoices and ledgers

## v2.2.0 — 2026-11-23

Backend redeploy needed

- Pick several customer types
- One set of types everywhere

## v2.1.2 — 2026-11-23

Backend redeploy needed

- Clearer invoice activity, due date, Collect balance, Not received

## v2.1.1 — 2026-11-21

Backend redeploy needed

- Alerts repair themselves and a Send test button

## v2.1.0 — 2026-11-21

Website only

- Calendar in every date filter, with day-by-day arrows

## v2.0.50 — 2026-11-21

Backend redeploy needed

- Admin backup download (Excel to read, Full file to restore)

## v2.0.49 — 2026-11-21

Website only

- Remove "Thoda aur, bas thoda aur." from the daily lines

## v2.0.48 — 2026-11-21

Backend redeploy needed

- Dashboard search, tappable numbers, pinned headers and filters

## v2.0.47 — 2026-11-20

Website only

- Dashboard order and show-more lists, clearer phone collections

## v2.0.46 — 2026-11-20

Backend redeploy needed

- Wider side panels with edge close, panel search/filters, invoice type filter

## v2.0.45 — 2026-11-19

Backend redeploy needed

- Track deletions (Audit log › Deleted), reason when money was collected, restore

## v2.0.44 — 2026-11-19

Backend redeploy needed

- Insights donuts side by side, full-width trend, tidier follow-up list

## v2.0.43 — 2026-11-19

Backend redeploy needed

- Tap a payment type in Insights to see its collections

## v2.0.42 — 2026-11-19

Backend redeploy needed

- Ledger Excel for Admin, calmer back-to-top, header alignment

## v2.0.41 — 2026-11-19

Backend redeploy needed

- Section jumps, back to top, ledger PDF share, Insights invoice search

## v2.0.40 — 2026-11-19

Website only

- Needs attention lists stacked
- Full bill-age badges

## v2.0.39 — 2026-11-19

Backend redeploy needed

- Payment mode required
- Admin can correct a collection's mode

## v2.0.38 — 2026-11-19

Website only

- Open row keeps its buttons visible

## v2.0.37 — 2026-11-19

Website only

- Open-row highlight works in dark mode

## v2.0.36 — 2026-11-19

Backend redeploy needed

- Payment modes match between Insights and Collections

## v2.0.35 — 2026-11-19

Backend redeploy needed

- Security fixes

## v2.0.34 — 2026-11-19

Backend redeploy needed

- Clear MR bells

## v2.0.33 — 2026-11-19

Website only

- Needs attention list no longer blinks on auto refresh

## v2.0.32 — 2026-11-19

Website only

- Key under the Overview owed bar

## v2.0.31 — 2026-11-19

Website only

- Collect button on Admin customer ledger cards (phone)

## v2.0.30 — 2026-11-18

Website only

- Last 15 days chip
- Trend lines only with real history

## v2.0.29 — 2026-11-18

Website only

- Hide Insights trend lines without enough history

## v2.0.28 — 2026-11-18

Website only

- Date picker without the small Done

## v2.0.27 — 2026-11-18

Website only

- Simpler date picker with clear
- MR months only

## v2.0.26 — 2026-11-18

Backend redeploy needed

- Started and stopped customers on Insights

## v2.0.25 — 2026-11-18

Website only

- Active customers change as a number

## v2.0.24 — 2026-11-18

Website only

- Hover values on Insights charts

## v2.0.23 — 2026-11-18

Backend redeploy needed

- Pick a range of months or quarters
- All time on Insights

## v2.0.22 — 2026-11-18

Backend redeploy needed

- Money owed by bill age

## v2.0.21 — 2026-11-18

Backend redeploy needed

- Removed invoices in the MR bell
- Cleaner unread look

## v2.0.20 — 2026-11-18

Backend redeploy needed

- Trophies, MR office updates, edit from ledger and Insights

## v2.0.19 — 2026-11-18

Backend redeploy needed

- Light / Dark / System appearance

## v2.0.18 — 2026-11-18

Backend redeploy needed

- Customers to follow up, based on each customer's own history

## v2.0.17 — 2026-11-18

Backend redeploy needed

- Overdue by credit days, month picker, Movers by rupees

## v2.0.16 — 2026-11-18

Backend redeploy needed

- Show more on Insights lists

## v2.0.15 — 2026-11-18

Website only

- One date control on Insights

## v2.0.14 — 2026-11-18

Backend redeploy needed

- Insights page and sales recovery view

## v2.0.13 — 2026-11-17

Backend redeploy needed

- Add invoice on Invoices page, alerts switch on top of the bell, "MR cleared a month" notification

## v2.0.12 — 2026-11-17

Backend redeploy needed

- Cleaner dashboards, This-month default, "month cleared" celebration

## v2.0.10 — 2026-11-17

Backend redeploy needed

- "Keep me signed in" — 30-day login renewed while used
- Unticked = 12 hours, this session only

## v2.0.9 — 2026-11-17

Website only

- Send waiting deletes when the app goes to the background
- Sticky delete errors

## v2.0.8 — 2026-11-17

Backend redeploy needed

- Multi-delete invoices and customers (Admin, up to 20)
- Invoice-count sorts

## v2.0.6 — 2026-11-17

Backend redeploy needed

- Customer to MR assignment lists unassigned first, then most invoices

## v2.0.5 — 2026-11-17

Website only

- MR filter (with Unassigned) in Customer to MR assignment

## v2.0.4 — 2026-11-17

Website only

- "Assigned MR" is a plain dropdown in the customer and add-invoice forms

## v2.0.3 — 2026-11-17

Backend redeploy needed

- "Unassigned" in the MR filter on Customers and Invoices

## v2.0.2 — 2026-11-17

Website only

- People filters are plain dropdowns (no typing cursor)

## v2.0.1 — 2026-11-17

Website only

- Today's date in the greeting banner
- Version number in the avatar menu
