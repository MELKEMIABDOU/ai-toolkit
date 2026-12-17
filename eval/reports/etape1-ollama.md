# Extraction ADV : ollama / qwen3:8b / extract_po.v1

- Cas : 10 ; entièrement justes : 8
- Exactitude globale : 98.1%
- Réponses : 10/10 ; exactitude sur les réponses : 98.1%
- Latence : médiane 4.0 s, max 10.8 s

| Champ | Exactitude | ≥ 95% |
|---|---|---|
| `customer` | 100% | ✅ |
| `lines.length` | 100% | ✅ |
| `lines[].description` | 100% | ✅ |
| `lines[].quantity` | 94% | ❌ |
| `lines[].reference` | 100% | ✅ |
| `lines[].unit_price` | 100% | ✅ |
| `order_date` | 100% | ✅ |
| `order_number` | 90% | ❌ |

## Cas en échec

- **po_03** : `order_number`
- **po_07** : `lines[0].quantity`
