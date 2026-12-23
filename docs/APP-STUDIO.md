# BAUBSA App Studio: custom iPhone apps

> Tell BAUBSA what you need your iPhone to do. We'll help turn your idea into an application.

App Studio is a separate BAUBSA business: it builds iPhone apps for individuals,
entrepreneurs, organizations and small businesses. It uses the same tools as Jarvis
(GitHub's Mac builder, xtool, Swift and SwiftUI) and can connect to Jarvis, automation and AI
when a customer needs that.

Apple's rules, checked on 2026-12-23: [research/IOS-REQUIREMENTS.md](research/IOS-REQUIREMENTS.md).

## What already existed (checked before building)

| Already in BAU | Reused for |
|---|---|
| `ios/Jarvis`, `ios/Career`: SwiftUI apps with Keychain, https-only clients and local reminders | the starter's patterns |
| `.github/workflows/ios.yml`: GitHub's Mac with Xcode 26.6 builds every app unsigned | building customer apps without owning a Mac |
| xtool on the laptop signs and installs over USB | demos on our own iPhone |
| `bau services`: orders, PayPal invoices on the owner's click | invoicing App Studio work later |

## The starter and the module library (`ios/Studio`)

- **The starter:** `StudioCore` (plain Swift, tested on Linux) and the SwiftUI screens on top.
  A new app describes its records as fields. The same list, form, summary, photos, export and
  reminders then work for it.
- **Modules:** `bau apps modules` lists every module, its hours and whether it's built yet.
  - **Built:** records database, offline storage, reminders, reports and CSV export,
    camera and photos, settings, AI assistant.
  - **Partly built:** scheduling (dates and reminders; no calendar grid or Apple Calendar sync
    yet).
  - **Not built yet:** voice input, documents, user accounts, sync between phones, payments,
    admin dashboard, analytics.
  - **Server modules:** accounts, sync and the admin dashboard need a server, which means
    hosting costs every month.
- **Native first:** Swift and SwiftUI. A cross-platform tool (Flutter, React Native) is
  considered only when a customer also needs Android, and it must be weighed against the
  extra cost of testing two platforms.

## The ten demonstrations

They are all in one showcase app, **BAUBSA Studio**, because a free Apple ID allows only 3 apps
on a phone. These are demonstrations, not promises that every feature is already available.
`bau apps demos` lists the modules each one uses.

| Demo | Problem it shows solved |
|---|---|
| Small Business Command Center | Sales, expenses and follow-ups in one list, with totals |
| Appointment and Booking Manager | Bookings with client, service, price and a reminder 30 minutes before |
| Personal Wellness Organizer | Habit check-ins with a nudge (not medical advice) |
| Family Life Organizer | Family chores and dates, by who |
| Contractor Field Manager | Jobs by stage, with a site photo and cost |
| Independent Artist Studio | Works, shows and income |
| Personal AI Assistant | A chat using the customer's own key with Groq or Gemini |
| Student Success Organizer | Assignments by class, with a reminder a day before |
| Local Community Hub | Events and volunteers needed |
| Mobile Inventory Manager | Items with a photo, count, place and restock date |

Every demo keeps its data on the phone, works offline and exports CSV.

## The customer workflow

`bau apps` keeps each project and the step it's at:

1. idea
2. requirements (`bau apps questions` lists the 12 discovery questions)
3. users
4. problem
5. features (`bau apps features`)
6. screens
7. estimate (`bau apps estimate`)
8. proposal (`bau apps proposal`)
9. approved
10. build
11. demo
12. testing
13. release-approved
14. delivered
15. maintenance

Building can't start before **approved**, and release can't come before **testing**.

```
bau apps new barber --customer "Main St Barbers" --demo booking --answer idea="Book haircuts"
bau apps show barber           # the answers, and the questions still open
bau apps estimate barber       # hours; money only with --rate
bau apps proposal barber --rate <your rate>
bau apps checklist             # testing, privacy, security, release
```

## Pricing and commercial model

**No prices are set here.** `bau apps estimate` gives hours as a range: discovery, each
module, testing at 20% of the build, and release. It shows dollars only when you give your own
hourly rate. Set the rate after you know your costs.

The models to choose from, once you set your numbers:
- **Paid discovery and design:** the screen-by-screen design, credited toward the build if
  they go ahead.
- **Fixed price in milestones:** design; a working demonstration; release.
- **Monthly maintenance:** keeping up with new iOS versions, fixes and small changes.
- **Hosting:** only for apps with accounts, sync or a dashboard.
- **Reusable business apps by subscription:** a demo turned into a ready app for one trade.
- **White label:** only where each customer has their own Apple account or a Custom-app
  arrangement, and the licences allow it.

Apple's own costs go into every proposal. The customer needs a paid Apple Developer account
($99 a year). A Small Business Program member pays Apple 15% on paid apps and In-App
Purchases.

## Delivery and maintenance

- **How customers receive the app:** App Store, an Unlisted App Store link, a Custom app for
  their staff through Apple Business Manager, or TestFlight for testing (90 days per build).
  The free-Apple-ID install we use on our own phone is never a customer delivery method.
- **What we never promise:** App Store approval or unrestricted direct installation. Apple
  reviews every App Store, Unlisted and Custom app.
- **Maintenance:** each new iOS version and each new Xcode requirement from Apple can need a
  rebuild. Every year, check developer.apple.com/news/upcoming-requirements/.

## The release checklist

`bau apps checklist` covers four areas. Nothing goes to a customer until every item is ticked.
- **Testing:** core tests, a CI build, every screen tried on a real iPhone, and the
  customer's demo with defects fixed.
- **Privacy:** App Privacy details, a privacy policy URL, a privacy manifest, plain
  permission texts, and in-app account deletion.
- **Security:** no secrets in code, Keychain only, https only, protected files.
- **Release:** written approval, the customer's Apple account, the delivery method,
  truthful screenshots, and support terms.

## Marketing

- **Portfolio:** screenshots and short screen recordings of the ten demos running on the
  iPhone, each with the problem it solves.
- **Honest wording:** every description says these are demonstrations, and makes no promise
  of App Store approval or of earnings.

Android: the same app for the tablet, see [ANDROID-APPS.md](ANDROID-APPS.md).
