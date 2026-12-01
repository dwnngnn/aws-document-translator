# DynamoDB Schema

## 1. Table Information

| Property | Value |
|---|---|
| Table Name | `TranslationHistory` |
| Partition Key | `user_id` (String) |
| Sort Key | `request_id` (String) |
| Billing Mode | `PAY_PER_REQUEST` |

## 2. Primary Key

Mỗi bản ghi được xác định bởi hai khóa:

- `user_id`: ID của người dùng.
- `request_id`: ID duy nhất của yêu cầu dịch.

Một người dùng có thể có nhiều yêu cầu dịch khác nhau. DynamoDB sử dụng `user_id` để nhóm các yêu cầu và `request_id` để phân biệt từng yêu cầu.

## 3. Attributes

| Attribute | Type | Description |
|---|---|---|
| `user_id` | String | ID người dùng |
| `request_id` | String | ID yêu cầu dịch |
| `file_name` | String | Tên tài liệu gốc |
| `file_type` | String | Định dạng tài liệu |
| `source_language` | String | Ngôn ngữ nguồn |
| `target_language` | String | Ngôn ngữ đích |
| `status` | String | Trạng thái xử lý |
| `input_s3_key` | String | S3 key của tài liệu đầu vào |
| `output_s3_prefix` | String | Prefix lưu tài liệu kết quả |
| `translate_job_id` | String | ID của Translate Job |
| `created_at` | String | Thời điểm tạo yêu cầu |
| `updated_at` | String | Thời điểm cập nhật gần nhất |
| `error_message` | String | Thông tin lỗi nếu có |

Các thuộc tính không có giá trị sẽ được bỏ qua, không lưu dưới dạng `null`.

## 4. Translation Status

Các trạng thái xử lý được sử dụng:

- `WAITING_UPLOAD`
- `UPLOADED`
- `SUBMITTED`
- `IN_PROGRESS`
- `COMPLETED`
- `COMPLETED_WITH_ERROR`
- `FAILED`
- `STOPPED`

## 5. Access Patterns

| Operation | DynamoDB Operation | Key |
|---|---|---|
| Lưu lịch sử dịch | `PutItem` | `user_id`, `request_id` |
| Lấy một yêu cầu | `GetItem` | `user_id`, `request_id` |
| Lấy lịch sử người dùng | `Query` | `user_id` |
| Cập nhật trạng thái | `UpdateItem` | `user_id`, `request_id` |

## 6. Notes

- Sử dụng `user_id` làm Partition Key và `request_id` làm Sort Key.
- Không cần tạo Global Secondary Index (GSI) cho các access pattern hiện tại.
- Sử dụng `PAY_PER_REQUEST` để tính phí theo số lượng request.
- Thời gian được lưu theo định dạng ISO 8601 UTC.
- DynamoDB hỗ trợ phân trang khi truy vấn lịch sử bằng `Query`.