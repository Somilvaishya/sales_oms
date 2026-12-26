# Sales OMS

A tablet app for taking sales orders into ERPNext (Frappe v16). It opens at `/oms` and can be installed as a PWA.

- Tap or hold-and-drag items, quantities, units and delivery remarks
- Orders are kept on the tablet and sent on a timer, so they can be taken without a connection
- App users cannot submit; the accounts team does
- Party-wise pending sheet, on screen and as PDF (also a button on Customer)

## Install

    bench get-app <repository url>
    bench --site <site> install-app sales_oms
    bench build --app sales_oms

Then, in **OMS Settings**: set the company, add the items to show, and optionally a price list,
default location and sync interval. Give app users the **OMS User** role.

Installing the PWA needs HTTPS (or localhost).

## Develop

    cd apps/sales_oms/frontend && npm test && npm run build
    bench --site <test site> run-tests --app sales_oms

Run the tests only on a throwaway site.
