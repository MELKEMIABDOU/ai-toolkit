# Extraction ADV : ollama / qwen3:8b / extract_po.v1

- Cas : 10 ; entièrement justes : 0
- Exactitude globale : 81.7%
- Latence : médiane 7.6 s, max 23.1 s

| Champ | Exactitude | ≥ 95% |
|---|---|---|
| `customer` | 100% | ✅ |
| `lines.length` | 100% | ✅ |
| `lines[].description` | 6% | ❌ |
| `lines[].quantity` | 100% | ✅ |
| `lines[].reference` | 100% | ✅ |
| `lines[].unit_price` | 100% | ✅ |
| `order_date` | 90% | ❌ |
| `order_number` | 70% | ❌ |

## Cas en échec

- **po_01** : `order_number`, `lines[0].description`
- **po_02** : `lines[0].description`, `lines[1].description`, `lines[2].description`
- **po_03** : `lines[0].description`
- **po_04** : `lines[0].description`
- **po_05** : `lines[0].description`
- **po_06** : `lines[0].description`
- **po_07** : `lines[0].description`
- **po_08** : `order_number`, `order_date`, `lines[0].description`, `lines[1].description`
- **po_09** : `order_number`, `lines[0].description`, `lines[1].description`
- **po_10** : `lines[0].description`, `lines[1].description`
