# claude-zalo-skills

[](https://github.com/duongxthanh/claude-zalo-skills/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow)](./LICENSE)

Kho các **[Claude Code](https://claude.com/claude-code) skill** làm việc với **Zalo**. Bạn nhờ Claude, nó sẽ dẫn bạn qua các thao tác trên [Zalo for Developers](https://developers.zalo.me) và tự wire code — không phải mò tài liệu Zalo hay dò lỗi `-14003` một mình.

<p align="center">
  <img src="./docs/screenshots/image.png" alt="Tin handoff thật do chatbot bắn vào Zalo qua OA" width="720">
  <br>
  <em>Tin handoff thật chatbot gửi vào Zalo qua OA — token-manager tự refresh (dữ liệu nhạy cảm đã che).</em>
</p>

> Zalo có nhiều "bẫy" ẩn khi tích hợp: `refresh_token` **xoay mỗi lần refresh** (làm sai → chatbot chết sau 25h), `redirect_uri` phải khai đúng chỗ (sai → `-14003`), hai cơ chế OA dễ nhầm (bấm nhầm → hủy liên kết app khác). Các skill ở đây **mã hoá sẵn** những bẫy đó thành quy trình chạy được.

## Vì sao cần skill, thay vì để AI tự mò?

Tài liệu Zalo không nói thẳng những bẫy này, nên cách **"hiển nhiên"** mà cả người lẫn AI hay chọn thường lại là **đường vòng tốn công**. Không có tri thức đã kiểm chứng, con trợ lý AI sẽ tự tin dẫn bạn đi sai — nghe rất hợp lý mà mất cả buổi.

Ví dụ thật khi tôi build cái repo này: để lấy OAuth token, đường mò tự nhiên là **đi triển khai xác thực domain thật + dựng hạ tầng redirect_uri** (deploy meta-tag/file verify lên server, cấu hình HTTPS, loay hoay với lỗi `-14003`…). Đó chính xác là hướng một agent sẽ đề xuất nếu không biết mẹo. Nhưng đường đúng ngắn hơn nhiều: chỉ cần điền Callback Url ở **Official Account → Thiết lập chung**, Zalo **tự sinh sẵn** link cấp quyền — chạy link đó là có `code`.

Skill này đã **trả giá cho những khúc mò đó rồi** (đúng/sai, ngõ cụt, thứ tự thao tác) và gói lại thành các bước chạy thẳng. Bạn — và con AI của bạn — không phải phát hiện lại từ đầu.

## Skills trong kho

| Skill | Dùng khi |
| --- | --- |
| [`creating-zalo-oa-chatbot`](./skills/creating-zalo-oa-chatbot) | Cho chatbot/script **gửi tin qua Zalo Official Account** — thông báo handoff, nhắc lịch, trả lời CSKH. Tạo app riêng → cấp quyền OA → đổi OAuth code lấy token → wire token-manager tự xoay refresh_token. |

*Kho sẽ có thêm skill Zalo khác (webhook nhận tin, ZNS template, Zalo Login…).*

## Cài đặt

**Là plugin Claude Code** — repo này là một marketplace tự host:

```
/plugin marketplace add duongxthanh/claude-zalo-skills
/plugin install zalo-oa-chatbot@claude-zalo-skills
```

**Hoặc thả skill vào trực tiếp** — copy thư mục `skills/creating-zalo-oa-chatbot/` vào `~/.claude/skills/`.

## Dùng

Trong project của bạn, chỉ cần nói với Claude:

> "Cho chatbot này gửi tin handoff qua Zalo OA giúp mình."

Claude sẽ dẫn bạn qua: tạo app Zalo riêng → xác thực domain → khai Callback Url ở OA → cấp quyền lấy `code` → đổi lấy token → và copy sẵn helper `zalo_oa.py` vào project, gửi 1 tin test để xác nhận chạy.

### Helper `zalo_oa.py`

File gửi tin **không phụ thuộc thư viện ngoài** (chỉ stdlib Python), copy thẳng vào project:

```python
from pathlib import Path
from zalo_oa import ZaloOA

CFG = Path(__file__).resolve().parent / "config" / ".zalo-config"
oa = ZaloOA(str(CFG))
oa.send(user_id, "🔔 Có khách cần tư vấn — anh/chị vào chốt giúp nhé.")
```

Điểm ăn tiền: `ZaloOA` **tự refresh access_token và ghi đè `refresh_token` đã xoay** trở lại file config — chatbot chạy 24/7 không chết vì token hết hạn.

Chạy trực tiếp cũng được:

```bash
python3 zalo_oa.py config/.zalo-config exchange-code "<CODE lấy từ Console Zalo>"
python3 zalo_oa.py config/.zalo-config send - "test handoff"
python3 zalo_oa.py config/.zalo-config recent   # lấy user_id người vừa nhắn OA
```

## Bảo mật

- **App Secret + refresh_token không bao giờ vào repo.** File config thật (`.zalo-config`) đã được `.gitignore`; chỉ `.zalo-config.example` được commit.
- Screenshot trong [`docs/screenshots/`](./docs/screenshots) che sẵn dữ liệu nhạy cảm (secret ẩn, SĐT/email + domain → placeholder). Xem hướng dẫn ở đó trước khi thêm ảnh.

## Đóng góp

PR/issue hoan nghênh. Mỗi skill có test stdlib chạy trong CI (`python3 test_zalo_oa.py`) — thêm skill mới thì kèm test tương tự.

## License

[MIT](./LICENSE) © 2026 Duong Xuan Thanh
