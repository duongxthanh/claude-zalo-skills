# Screenshots

Ảnh minh hoạ quy trình trong [`skills/creating-zalo-oa-chatbot`](../../skills/creating-zalo-oa-chatbot). **Đã che dữ liệu nhạy cảm** (App Secret ẩn sẵn, số điện thoại/email → placeholder, domain thật → `your-bot.example.com`).

Lưu ảnh vào đây với tên gợi ý sau (README gốc và SKILL.md tham chiếu tới):

| File | Màn hình | Ghi chú |
| --- | --- | --- |
| `01-app-info.png` | **Thông tin ứng dụng** (`developers.zalo.me/app/<id>/settings`) | App ID (công khai) + Khóa bí mật (ẩn `••••`) + trạng thái "Đang hoạt động". SĐT/email đã che. |
| `02-oa-callback-url.png` | **Official Account → Thiết lập chung** (`/oa/settings`) | "Official Account Callback Url" + "Đường dẫn yêu cầu cấp quyền" Zalo tự sinh — đúng chỗ xử lý lỗi `-14003`. Domain đã đổi thành `your-bot.example.com`. |

> ⚠️ Trước khi commit ảnh: kiểm lại **không** còn App Secret dạng chữ, access/refresh token, số điện thoại/email thật, hay domain nội bộ. Nếu lỡ hiện, che (black-box) rồi mới commit.
