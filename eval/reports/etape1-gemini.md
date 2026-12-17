# Extraction ADV : gemini / gemini-3.5-flash / extract_po.v1

- Cas : 10 ; entièrement justes : 6
- Exactitude globale : 57.7%
- Réponses : 6/10 ; exactitude sur les réponses : 100.0%
- Latence : médiane 15.5 s, max 156.6 s

| Champ | Exactitude | ≥ 95% |
|---|---|---|
| `customer` | 60% | ❌ |
| `lines.length` | 60% | ❌ |
| `lines[].description` | 56% | ❌ |
| `lines[].quantity` | 56% | ❌ |
| `lines[].reference` | 56% | ❌ |
| `lines[].unit_price` | 56% | ❌ |
| `order_date` | 60% | ❌ |
| `order_number` | 60% | ❌ |

## Cas en échec

- **po_07** : ProviderError: 429 Too Many Requests (essai 3/3) : {
  "error": {
    "code": 429,
    "message": "You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: https://aistudio.google.com/docs/rate-limits. To monitor your current usage, head to: https://aistudio.google.com/rate-limit. \n*
- **po_08** : ProviderError: 429 Too Many Requests (essai 3/3) : {
  "error": {
    "code": 429,
    "message": "You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: https://aistudio.google.com/docs/rate-limits. To monitor your current usage, head to: https://aistudio.google.com/rate-limit. \n*
- **po_09** : ProviderError: 429 Too Many Requests (essai 3/3) : {
  "error": {
    "code": 429,
    "message": "You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: https://aistudio.google.com/docs/rate-limits. To monitor your current usage, head to: https://aistudio.google.com/rate-limit. \n*
- **po_10** : ProviderError: 429 Too Many Requests (essai 3/3) : {
  "error": {
    "code": 429,
    "message": "You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: https://aistudio.google.com/docs/rate-limits. To monitor your current usage, head to: https://aistudio.google.com/rate-limit. \n*
