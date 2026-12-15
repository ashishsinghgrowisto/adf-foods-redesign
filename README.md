# ADF Foods – website redesign (prototype)

Redesign of the corporate, non-transactional website for ADF Foods Limited (adf-foods.com), prepared by Growisto.

- **Generator:** `build/build.py` builds every page into `public/` from the content captured off the live site (`data/`). Run `python3 build/build.py`, then deploy `public/`.
- **Content:** every page, product, document and bio on the live site is carried over. Placeholder testimonials and dummy articles from the live site are left out.
- **Products:** each product gets its own detail page under `/products/`. There is no cart or checkout. Product pages offer **Buy on Amazon** (ADF's official storefront, links pending from ADF) and **Trade / bulk enquiry**.
- **Facts:** only verified figures are used (55+ countries, 180+ distributors, since 1932). Figures still to be confirmed by ADF are underlined with a dotted line.
- **Forms:** forms validate input and show a confirmation, but they are not yet connected to a mailbox or CRM.
- **Images:** loaded from adf-foods.com for this prototype. They move to the new site's media library at build.
- **Search engines:** the prototype is set to `noindex` and `robots.txt` blocks crawling.

## Templates
Home, About, Leadership, Culture, Brand portfolio, Brand, Product range hub, Product listing, Product detail, Investors hub, Investor document library, Investor awareness, CSR, ADF Kitchen, Article, Media, In the news, Careers, Contact, Catalogue / lead form, FAQ, Legal, 404.
