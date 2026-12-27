# Mobile data packages in Thailand

`packs.json`: packages on sale, read once a day from the providers' own public pages, prices with VAT. `read` is the day a price was last seen there. Prices can change at any time: the provider's page is what counts. Not connected with any provider.

- `rules.json`: which pages, and how each price is found.
- `read.py`: reads them. What is not found, or looks wrong, keeps its old price and its old day.
- `test_read.py`: `python3 test_read.py`
