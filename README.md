# Pokémon portfolio

## [▶ Open the portfolio](https://claude.ai/artifact/GrViYAEB67WD8vmpmZG8j4)

Browse the collection by category, with pictures, grades, market prices and price ranges.

## Pikachu deal finder

**[Open the deal finder](https://leop89.github.io/pikachu-deals/)**

Find vintage English Pikachu cards on eBay for less than they usually sell for. The site is free, works on a phone and needs no sign-in.

1. Pick your printing on the card.
2. Open a ready-made eBay search for it.
3. Enter a price to see whether it's a deal.
4. Save the good ones to your shortlist, which stays in your own browser.

### What counts as a deal

Price plus shipping must be at least 20% and $5 under the card's usual price in `config.json`.

- **Buy It Now:** listings appear once, then again only if the price drops.
- **Auctions:** those ending within 25 hours appear with a maximum bid. The current bid is not the final price.
- **No target price:** promos, Base Set 2, Neo Genesis, Legendary Collection, and grades without a price are listed for you to judge. Add prices in `config.json` to have them checked.

Useful settings in `config.json`: `discount`, `min_saving`, `max_price`, `min_feedback_percent`, `cards` and `exclude_words`.

### Limits

- Usual prices were estimated on 28 December 2026 from public price guides, which often disagree. Jungle Unlimited PSA 10 was corrected on 30 December. Refresh them every month or so from eBay sold listings.
- Cards are identified from the title alone. Raw cards with no stated condition are priced as lightly played. Always check the photos.
- Only US listings in US dollars are searched.

### Optional: the daily checker

`pikachu_deals.py` does the search for you once a day and writes a one-page report. It uses eBay's official Browse API, which needs an approved eBay developer account. It only searches: it never bids or buys. It needs Python 3.9 or newer and nothing else.

<details>
<summary>How to run it</summary>

#### Try it with made-up listings

```
python pikachu_deals.py --demo --open
```

On a Mac, use `python3`.

#### Run it every day at 9:00

The computer must be on at that time.

**Windows** (use your own folder path):

```
schtasks /Create /SC DAILY /ST 09:00 /TN PikachuDeals /TR "py C:\pikachu-deals\pikachu_deals.py --open"
```

**Mac:** run `crontab -e` and add this line (use your own folder path):

```
0 9 * * * /usr/bin/python3 "$HOME/pikachu-deals/pikachu_deals.py" --open
```

Keep the folder directly in your home folder, because macOS can block scheduled jobs from reading Documents, Desktop and Downloads.

#### Prices and tests

`docs/index.html` is the website and has its own copy of the prices, so update it when you change `config.json`. To run the tests:

```
python -m unittest
```

</details>
