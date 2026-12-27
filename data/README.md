# Datasets (`ecom-reco-sys`)

## Built-in Deterministic Sample Dataset

`backend/scripts/seed_data.py` generates a reproducible, internally consistent catalog and interaction dataset (RNG seed `20261227`) with zero external downloads required:

- **120 products** across **8 categories** and **12 brands**
- Realistic product titles, descriptions, SKUs, attributes, tags, prices, discounts, ratings, review counts, and stock quantities
- **18 customer accounts** (1 demo shopper + 16 interest-clustered personas) + **1 admin account**
- Historical browsing, click, wishlist, add-to-cart, and multi-item purchase transactions containing realistic co-purchase bundles
- Sample search logs

## External Dataset Compatibility (Retailrocket)

To import a compatible product CSV (e.g., preprocessed from the Retailrocket E-commerce Dataset):

```bash
python backend/scripts/import_csv.py data/sample/products_sample.csv
```

Expected CSV columns:
`sku,title,description,category,brand,price,discount_percent,rating,review_count,stock_quantity,tags,image_url`

**Attribution & License:**
- Retailrocket Recommender System Dataset (Kaggle): https://www.kaggle.com/datasets/retailrocket/ecommerce-dataset (check Kaggle dataset terms before redistributing raw files; raw CSVs are gitignored).
- Built-in sample catalog and synthetic personas were authored specifically for `ecom-reco-sys` demonstration and testing.
