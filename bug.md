# BÁO CÁO LỖI PHÂN QUYỀN KHI TRIỂN KHAI TRÊN AWS ACADEMY LAB (NHÓM 4)

- **Môi trường thử nghiệm**: AWS Academy Lab – *Cloud Web Application Builder*
- **Account ID**: `174741165015`
- **Region**: `us-east-1` (US East – N. Virginia)
- **Lambda Function**: `aws-document-translator-api-nhom4` (Runtime: Python 3.12, Execution Role: `LabRole`)

---

## 1. Bảng thống kê lỗi theo đúng thứ tự giai đoạn

| STT | Giai đoạn | Dịch vụ | Quyền thực thi (Principal) | Hành động / Mã lỗi | Nguyên nhân |
| --- | --- | --- | --- | --- | --- |
| 1 | **Giai đoạn 3** *(Tạo bảng DynamoDB)* | **DynamoDB** | `voclabs` *(tài khoản Console)* | `dynamodb:CreateTable` trên `table/TranslationHistory` — `AccessDenied` (`no identity-based policy allows...`) | Tài khoản Lab không được cấp quyền tạo bảng DynamoDB |
| 2 | **Giai đoạn 4** *(Kiểm tra & cấu hình IAM `LabRole`)* | **IAM** | `voclabs` *(tài khoản Console)* | `iam:AttachRolePolicy` trên `role/LabRole` — **Explicit deny** (cả SCP `Root` lẫn Identity-based policy) | AWS Academy khóa cứng quyền chỉnh sửa `LabRole`, không cho gắn thêm `TranslateFullAccess` |
| 3 | **Giai đoạn 5** *(Kiểm thử AWS Lambda)* | **Amazon Translate** *(gọi từ Lambda)* | `LabRole` (`aws-document-translator-api-nhom4`) | `translate:TranslateText` — `AccessDeniedException` (`no identity-based policy allows...`) | `LabRole` của bài Lab này không chứa quyền gọi dịch vụ Amazon Translate |
| 4 | **Giai đoạn 5** *(Kiểm thử AWS Lambda)* | **DynamoDB** *(gọi từ Lambda)* | `LabRole` (`aws-document-translator-api-nhom4`) | `dynamodb:PutItem` — `ResourceNotFoundException` (`Requested resource not found`) | Hệ quả trực tiếp của lỗi #1: bảng `TranslationHistory` chưa tồn tại *(Lambda có quyền gọi `PutItem` nhưng không tìm thấy bảng)* |
| 5 | **Giai đoạn 7** *(Tạo API Gateway)* | **API Gateway** | `voclabs` *(tài khoản Console)* | `apigateway:PUT` trên `arn:aws:apigateway:us-east-1::/apis` — `AccessDenied` (`no identity-based policy allows...`) | Tài khoản Lab không được cấp quyền tạo HTTP API trong API Gateway |

---

## 2. Thành phần đã hoạt động bình thường
- **Giai đoạn 2 (Amazon S3)**: Tạo S3 Bucket và cấu hình CORS thành công.
- **Giai đoạn 5 (AWS Lambda & CloudWatch Logs)**: Tạo hàm `aws-document-translator-api-nhom4`, upload `backend-deploy.zip`, thực thi đúng `lambda_function.lambda_handler` và ghi CloudWatch Logs thành công.

---

## 3. Kết luận & Đề xuất
- Toàn bộ 5 lỗi trên đều xuất phát từ **giới hạn phân quyền (IAM / SCP) của bài Lab *Cloud Web Application Builder***, không phải lỗi source code hay thao tác triển khai.
- **Đề xuất**: Chuyển sang môi trường **AWS Academy Learner Lab** (có cấp quyền đầy đủ cho S3, DynamoDB, Lambda, Amazon Translate và API Gateway) để triển khai hoàn chỉnh dự án.
