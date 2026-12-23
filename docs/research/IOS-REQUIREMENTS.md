# What Apple requires to build and deliver an iPhone app (checked 2026-12-23)

Every fact below was read on Apple's own pages on 2026-12-23. Re-check before quoting a
customer: Apple changes these.

## Building

| Fact | Apple's page |
|---|---|
| Since April 28, 2026, App Store uploads must be built with **Xcode 26 or later** and an iOS 26 SDK. | developer.apple.com/news/upcoming-requirements/ |
| Since September 9, 2026, iOS apps uploaded must target **iOS 13 or later**. | same |
| BAU has no Mac. GitHub's Mac runners build our apps (`.github/workflows/ios.yml`). On 2026-12-23 the Apple-chip runner (`macos-latest`) had **Xcode 26.6**, which meets the rule, but was out of capacity, so CI uses the Intel runner (`macos-15-intel`, **Xcode 16.4**). That's fine for building and testing, but **not for App Store uploads**: a release build for a customer must run on `macos-latest` (Xcode 26). | our CI logs |
| Swift and SwiftUI are Apple's own language and screen kit. Our apps use them with no extra frameworks. The core of each app is plain Swift, so its tests also run on Linux. | `ios/*/Package.swift` |

## Accounts and signing

| | Free Apple ID ("Personal Team") | Apple Developer Program | Enterprise Program |
|---|---|---|---|
| Cost | $0 | **$99 a year** (individual or organization) | **$299 a year** |
| Limits | Profiles and apps **expire after 7 days**; **3 devices**; **3 apps per device**; 10 App IDs a week | App Store, TestFlight, Ad Hoc (100 devices per product family per membership year) | Only for apps used inside the company; needs 100+ employees, a D-U-N-S number and a public website |
| Page | developer.apple.com/help/account/basics/about-your-developer-account | developer.apple.com/programs/ | developer.apple.com/programs/enterprise/ |

Nonprofits, accredited schools and government bodies can ask for a fee waiver. A sole
proprietor or a one-person business can't (developer.apple.com/help/account/membership/fee-waivers).

## Ways to deliver an app

| Method | Who it suits | What Apple says |
|---|---|---|
| **App Store** | the public | Paid membership; App Review; 175 regions |
| **Unlisted app** | a customer's clients who get a link | Reachable only through a direct link; not for betas; it must have passed App Review |
| **Custom app** (Apple Business Manager or Apple School Manager) | one company's staff | Delivered by device management (MDM) or redemption codes; must be chosen before App Review approves the app |
| **TestFlight** | testers and demos | Up to 100 internal and 10,000 external testers; a build lasts **90 days**; App Review checks the first build sent to external testers |
| **Ad Hoc** | a few named devices | Up to 100 devices per product family per membership year |
| **Free Apple ID sideload** | our own phone only | 7 days, 3 apps; **never a delivery method for customers** |
| **EU alternative distribution** | EU users | Alternative marketplaces or the developer's own website, with Apple authorization and notarization; 5% Core Technology Commission from October 1, 2026 (developer.apple.com/support/dma-and-apps-in-the-eu/) |

## Privacy and review

- **App Privacy details** ("nutrition labels") are required for every new app and update,
  covering data the developer and any third parties collect. **A privacy policy URL is
  required** (developer.apple.com/app-store/app-privacy-details/).
- Since May 1, 2024, uploads must give an **approved reason** for each listed "required
  reason" API in a privacy manifest (upcoming-requirements). The manifest documentation page
  didn't load on 2026-12-23: read it before the first submission.
- Since June 30, 2022, any app that lets people **create an account must let them delete it
  from inside the app** (guideline 5.1.1(v)).
- **Payments:** digital features unlocked in the app must use In-App Purchase (3.1.1).
  Physical goods and services used outside the app must use other payment methods, such as
  Apple Pay or a card (3.1.3(e)). The Small Business Program commission is **15%** for
  developers under $1M in proceeds the year before
  (developer.apple.com/app-store/small-business-program/).

## What this means for BAUBSA

- We never promise App Store approval or direct installation. The customer (or BAUBSA for
  the customer) needs a paid Apple account to deliver an app.
- Demos for prospects are shown on our phone or through TestFlight. That's why the
  demonstrations are one showcase app (`ios/Studio`): a free Apple ID allows only 3 apps.
