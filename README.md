# Sales OMS

A tablet app for taking sales orders into ERPNext (Frappe v15 and v16). It opens at `/oms` and can be installed as a PWA.

- Tap or hold-and-drag items, quantities, units and delivery remarks
- An item is ordered first in its Print UOM (with Business Needed Solutions), else in its Default Unit of Measure
- Orders are kept on the tablet and sent on a timer, so they can be taken without a connection
- App users cannot submit; the accounts team does
- A draft can be cancelled from the tablet, unless it was changed after the tablet loaded it
- The items a party was invoiced most often in the last two years come first
- Speak or paste an order: what was understood opens as cards with photo, quantity and unit, and only a tap adds them
- The sales person always chooses the delivery date; an order without one waits on the tablet
- With Business Needed Solutions: the party's statement of account (its Party GL), this fiscal year or the last.
  Needs Node.js on the server; if it is not found, set `node_path` in the site config
- With Excom: the draft order and the party ledger as a PDF on WhatsApp, to a mobile number ERPNext has for the party or
  to the sender. Choose the account and the approved templates (document header) in OMS Settings. Each send is kept in
  **OMS WhatsApp Log**. For a party without a number the sales person proposes a contact; accounts approves it under
  **OMS Contact Request**
- One open draft per party: further orders are added to it until it is submitted
- Party-wise pending sheet, on screen and as PDF (also a button on Customer)

## Install

    bench get-app <repository url>
    bench --site <site> install-app sales_oms
    bench build --app sales_oms

Then, in **OMS Settings**: set the company, add the items to show, and optionally a price list,
default cost center (or location), sync interval and the delivery days offered as a quick choice. Give app users the **OMS User** role.

On each **Sales Person**, pick the login in **OMS User**. That user sees the customers whose Sales Team
has that Sales Person (or one below it). System Manager, Accounts Manager and Accounts User see all.

Installing the PWA needs HTTPS (or localhost).

## Develop

    cd apps/sales_oms/frontend && npm run build
