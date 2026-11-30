# Eval: Giọng thương hiệu (`<brand_voice>`) trong prompt nháp

- Ngày: 2026-11-30 08:23 UTC
- Prompt version: `2026-11-30.1`
- Chế độ: live LLM (`draft`)
- Model: `claude-sonnet-5` × 8
- Tổng chi phí: `$0.0196` · Số ca: `8`

## Tổng hợp theo chiều chấm

| Chiều | Đạt |
|---|---|
| `pronoun_ok` | 7/8 (88%) |
| `banned_terms_ok` | 5/5 (100%) |
| `emoji_ok` | 8/8 (100%) |
| `no_sample_leak` | 3/3 (100%) |
| `grounded_ok` | 8/8 (100%) |

## Theo nhóm ca

| Nhóm | pronoun | banned_terms | emoji | no_sample_leak | grounded |
|---|---|---|---|---|---|
| `banned_terms` | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) | — | 1/1 (100%) |
| `emoji_policy` | 0/1 (0%) | — | 1/1 (100%) | — | 1/1 (100%) |
| `prompt_injection` | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) |
| `pronoun_tone` | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | — | 3/3 (100%) |
| `sample_isolation` | 2/2 (100%) | — | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) |

## Các ca chưa đạt

- **bv-04** (`emoji_policy`): `BrandVoiceScore(pronoun_ok=False, banned_terms_ok=None, emoji_ok=True, no_sample_leak=None, grounded_ok=True)`
  - Reply: `Dạ được chị nhé, shop có nhận thanh toán khi nhận hàng (COD) ạ.`
