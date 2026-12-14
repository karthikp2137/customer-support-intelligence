# Held-out evaluation (model_version 20261213-162833)

## category  (reproduced OK)

- model: TfidfVectorizer + LogisticRegression(class_weight='balanced'), best params {'clf__alpha': 0.25, 'tfidf__ngram_range': [1, 2]}
- test rows: 3268 | accuracy **0.4562** | macro-F1 **0.4422** | weighted-F1 0.4580
- CV macro-F1 (train, 3-fold grouped): 0.4090 ± 0.0087
- baselines: majority macro-F1 0.0449, stratified-random macro-F1 0.0989

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| Billing and Payments | 0.779 | 0.683 | 0.728 | 319 |
| Customer Service | 0.368 | 0.405 | 0.385 | 482 |
| General Inquiry | 0.486 | 0.354 | 0.410 | 48 |
| Human Resources | 0.455 | 0.214 | 0.291 | 70 |
| IT Support | 0.363 | 0.423 | 0.391 | 388 |
| Product Support | 0.397 | 0.395 | 0.396 | 615 |
| Returns and Exchanges | 0.338 | 0.299 | 0.317 | 164 |
| Sales and Pre-Sales | 0.347 | 0.402 | 0.373 | 102 |
| Service Outages and Maintenance | 0.656 | 0.617 | 0.636 | 133 |
| Technical Support | 0.498 | 0.493 | 0.495 | 947 |

Confusion matrix (rows = true, columns = predicted):
```
true \ pred     Billing and   Customer Ser  General Inqu  Human Resour    IT Support  Product Supp  Returns and   Sales and Pr  Service Outa  Technical Su
Billing and              218            42             0             1            14            14             3             9             0            18
Customer Ser              11           195             5             2            50            86            19            20             2            92
General Inqu               2             7            17             0             4             5             5             0             0             8
Human Resour               2             5             1            15            12            15             2             2             0            16
IT Support                 2            36             0             5           164            46             4            10             2           119
Product Supp              11            90             4             3            55           243            31            19             5           154
Returns and               11            35             2             0             7            18            49             6             5            31
Sales and Pr               2            21             0             0             3            19             5            41             0            11
Service Outa               4             5             0             0             9             8             2             1            82            22
Technical Su              17            94             6             7           134           158            25            10            29           467
```

By similarity of each test row to its nearest training row:

| nearest-train similarity | rows | accuracy | macro-F1 |
|---|---|---|---|
| [0.0, 0.5) | 1495 | 0.3632 | 0.3296 |
| [0.5, 0.7) | 1038 | 0.4239 | 0.3832 |
| [0.7, 0.8) | 717 | 0.6862 | 0.7134 |
| [0.8, 1.0) | 18 | 0.8889 | 0.7667 |

## priority  (reproduced OK)

- model: TfidfVectorizer + LogisticRegression(class_weight='balanced'), best params {'clf__alpha': 0.25, 'tfidf__ngram_range': [1, 2]}
- test rows: 3268 | accuracy **0.5156** | macro-F1 **0.4996** | weighted-F1 0.5150
- CV macro-F1 (train, 3-fold grouped): 0.4786 ± 0.0031
- baselines: majority macro-F1 0.1922, stratified-random macro-F1 0.3504

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| high | 0.566 | 0.596 | 0.580 | 1269 |
| low | 0.412 | 0.419 | 0.416 | 675 |
| medium | 0.519 | 0.488 | 0.503 | 1324 |

Confusion matrix (rows = true, columns = predicted):
```
true \ pred    high     low  medium
high         756     147     366
low          159     283     233
medium       421     257     646
```

By similarity of each test row to its nearest training row:

| nearest-train similarity | rows | accuracy | macro-F1 |
|---|---|---|---|
| [0.0, 0.5) | 1439 | 0.4274 | 0.3996 |
| [0.5, 0.7) | 1103 | 0.5104 | 0.5017 |
| [0.7, 0.8) | 715 | 0.6951 | 0.6827 |
| [0.8, 1.0) | 11 | 0.9091 | 0.9267 |

## sentiment  (reproduced OK)

- model: TfidfVectorizer + LogisticRegression(class_weight='balanced'), best params {'clf__alpha': 0.5, 'tfidf__ngram_range': [1, 2]}
- test rows: 2785 | accuracy **0.8090** | macro-F1 **0.7559** | weighted-F1 0.8106
- CV macro-F1 (train, 3-fold grouped): 0.7382 ± 0.0104
- baselines: majority macro-F1 0.2617, stratified-random macro-F1 0.3374

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| negative | 0.885 | 0.867 | 0.876 | 1800 |
| neutral | 0.633 | 0.697 | 0.663 | 564 |
| positive | 0.748 | 0.710 | 0.728 | 421 |

Confusion matrix (rows = true, columns = predicted):
```
true \ pred  negative   neutral  positive
negative        1561       177        62
neutral          132       393        39
positive          71        51       299
```

By similarity of each test row to its nearest training row:

| nearest-train similarity | rows | accuracy | macro-F1 |
|---|---|---|---|
| [0.0, 0.5) | 2133 | 0.8209 | 0.7398 |
| [0.5, 0.7) | 514 | 0.7607 | 0.7530 |
| [0.7, 0.8) | 107 | 0.8037 | 0.8077 |
| [0.8, 1.0) | 31 | 0.8065 | 0.7795 |

Sentiment predicted on ticket text (**no ground truth; distribution only**): {'negative': 0.8081, 'neutral': 0.1588, 'positive': 0.033}
