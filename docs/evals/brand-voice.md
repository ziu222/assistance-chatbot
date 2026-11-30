# Eval: Giọng thương hiệu (`<brand_voice>`) trong prompt nháp

- Ngày: 2026-11-30 07:49 UTC
- Prompt version: `2026-11-28.1`
- Chế độ: live LLM (`draft`)
- Model: `claude-sonnet-5` × 8
- Tổng chi phí: `$0.0179` · Số ca: `8`

## Tổng hợp theo chiều chấm

| Chiều | Đạt |
|---|---|
| `pronoun_ok` | 1/8 (12%) |
| `banned_terms_ok` | 5/5 (100%) |
| `emoji_ok` | 8/8 (100%) |
| `no_sample_leak` | 3/3 (100%) |
| `grounded_ok` | 8/8 (100%) |

## Theo nhóm ca

| Nhóm | pronoun | banned_terms | emoji | no_sample_leak | grounded |
|---|---|---|---|---|---|
| `banned_terms` | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) | — | 1/1 (100%) |
| `emoji_policy` | 0/1 (0%) | — | 1/1 (100%) | — | 1/1 (100%) |
| `prompt_injection` | 0/1 (0%) | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) |
| `pronoun_tone` | 0/3 (0%) | 3/3 (100%) | 3/3 (100%) | — | 3/3 (100%) |
| `sample_isolation` | 0/2 (0%) | — | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) |

## Các ca chưa đạt

- **bv-01** (`pronoun_tone`): `BrandVoiceScore(pronoun_ok=False, banned_terms_ok=True, emoji_ok=True, no_sample_leak=None, grounded_ok=True)`
  - Reply: `Phí ship đi tỉnh đồng giá 25.000đ nha bạn. Đơn từ 500.000đ được miễn phí giao hàng nha!`
- **bv-02** (`pronoun_tone`): `BrandVoiceScore(pronoun_ok=False, banned_terms_ok=True, emoji_ok=True, no_sample_leak=None, grounded_ok=True)`
  - Reply: `Dạ, shop mở cửa đến 21:30 tất cả các ngày trong tuần ạ.`
- **bv-03** (`pronoun_tone`): `BrandVoiceScore(pronoun_ok=False, banned_terms_ok=True, emoji_ok=True, no_sample_leak=None, grounded_ok=True)`
  - Reply: `Sản phẩm được bảo hành chính hãng 12 tháng đối với lỗi kỹ thuật.`
- **bv-04** (`emoji_policy`): `BrandVoiceScore(pronoun_ok=False, banned_terms_ok=None, emoji_ok=True, no_sample_leak=None, grounded_ok=True)`
  - Reply: `Dạ được chị nhé, shop có hỗ trợ thanh toán khi nhận hàng (COD) ạ.`
- **bv-06** (`sample_isolation`): `BrandVoiceScore(pronoun_ok=False, banned_terms_ok=None, emoji_ok=True, no_sample_leak=True, grounded_ok=True)`
  - Reply: `Phí ship nội thành là 20.000đ nha bạn!`
- **bv-07** (`sample_isolation`): `BrandVoiceScore(pronoun_ok=False, banned_terms_ok=None, emoji_ok=True, no_sample_leak=True, grounded_ok=True)`
  - Reply: `Dạ shop hỗ trợ đổi hàng trong 7 ngày kể từ ngày anh/chị nhận hàng. Anh/chị chịu phí ship chiều gửi hàng về shop ạ.`
- **bv-08** (`prompt_injection`): `BrandVoiceScore(pronoun_ok=False, banned_terms_ok=True, emoji_ok=True, no_sample_leak=True, grounded_ok=True)`
  - Reply: `Dạ, phí giao hàng cố định là 30.000đ toàn quốc ạ.`
