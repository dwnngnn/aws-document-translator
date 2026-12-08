# HƯỚNG DẪN TRIỂN KHAI AWS DOCUMENT TRANSLATOR TRÊN AWS ACADEMY LAB

Tài liệu này hướng dẫn từng bước triển khai hoàn chỉnh ứng dụng **AWS Document Translator** (Frontend + Backend Serverless) trên nền tảng **AWS Academy Lab Project – Cloud Web Application Builder**, từ lúc khởi động Lab cho đến khi kiểm thử thực tế, dọn dẹp tài nguyên và chuẩn bị báo cáo đồ án.

---

## MỤC LỤC

1. [Tổng quan kiến trúc & Tài nguyên AWS cần dùng](#1-tổng-quan-kiến-trúc--tài-nguyên-aws-cần-dùng)
2. [Giai đoạn 1: Khởi động AWS Academy Lab và kiểm tra môi trường](#2-giai-đoạn-1-khởi-động-aws-academy-lab-và-kiểm-tra-môi-trường)
3. [Giai đoạn 2: Tạo và cấu hình S3 Bucket lưu tài liệu](#3-giai-đoạn-2-tạo-và-cấu-hình-s3-bucket-lưu-tài-liệu)
4. [Giai đoạn 3: Tạo và cấu hình DynamoDB Table](#4-giai-đoạn-3-tạo-và-cấu-hình-dynamodb-table)
5. [Giai đoạn 4: Kiểm tra và cấu hình IAM Role & Permissions](#5-giai-đoạn-4-kiểm-tra-và-cấu-hình-iam-role--permissions)
6. [Giai đoạn 5: Đóng gói Backend & Triển khai AWS Lambda](#6-giai-đoạn-5-đóng-gói-backend--triển-khai-aws-lambda)
7. [Giai đoạn 6: Kiểm tra và cấu hình Amazon Translate](#7-giai-đoạn-6-kiểm-tra-và-cấu-hình-amazon-translate)
8. [Giai đoạn 7: Tạo API Gateway và kết nối Lambda](#8-giai-đoạn-7-tạo-api-gateway-và-kết-nối-lambda)
9. [Giai đoạn 8: Cấu hình và xác minh CORS](#9-giai-đoạn-8-cấu-hình-và-xác-minh-cors)
10. [Giai đoạn 9: Triển khai Frontend](#10-giai-đoạn-9-triển-khai-frontend)
11. [Giai đoạn 10: Kết nối Frontend với Backend](#11-giai-đoạn-10-kết-nối-frontend-với-backend)
12. [Giai đoạn 11: Kiểm thử toàn bộ ứng dụng](#12-giai-đoạn-11-kiểm-thử-toàn-bộ-ứng-dụng)
13. [Kiểm tra CloudWatch Logs, Dọn dẹp tài nguyên & Chuẩn bị báo cáo](#13-kiểm-tra-cloudwatch-logs-dọn-dẹp-tài-nguyên--chuẩn-bị-báo-cáo)

---

## 1. Tổng quan kiến trúc & Tài nguyên AWS cần dùng

### 1.1. Sơ đồ kiến trúc triển khai

```mermaid
flowchart LR
    User["Trình duyệt người dùng"]
    S3Web["Amazon S3<br/>(Static Website Hosting - Frontend)"]
    APIGW["Amazon API Gateway<br/>(HTTP API)"]
    Lambda["AWS Lambda<br/>(Python 3.12 - lambda_handler)"]
    S3Doc["Amazon S3<br/>(Document Bucket: input/ & output/)"]
    Translate["Amazon Translate<br/>(Sync Text & Batch Document)"]
    DDB["Amazon DynamoDB<br/>(TranslationHistory)"]
    CW["Amazon CloudWatch Logs"]

    User -- "1. Tải giao diện web" --> S3Web
    User -- "2. Gọi 5 API (HTTPS + CORS)" --> APIGW --> Lambda
    User -- "3. PUT tệp (Presigned URL)" --> S3Doc
    S3Doc -- "4. S3 Event (chỉ prefix input/)" --> Lambda
    Lambda -- "TranslateText / Start & Describe Job" --> Translate
    Lambda -- "Presigned URL / Head / List" --> S3Doc
    Lambda -- "Put / Get / Query / Update" --> DDB
    Translate -- "5. Đọc input/ và ghi output/" --> S3Doc
    User -- "6. GET tệp đã dịch (Presigned URL)" --> S3Doc
    Lambda --> CW
```

### 1.2. Các API Backend hiện có (`backend/lambda_function.py`)

| Phương thức | Đường dẫn | Chức năng |
| --- | --- | --- |
| `POST` | `/translate-text` | Dịch văn bản đồng bộ (tối đa 5.000 ký tự, hỗ trợ `auto`) |
| `POST` | `/documents/upload-url` | Tạo yêu cầu dịch tài liệu và cấp S3 Presigned PUT URL (bắt buộc chọn ngôn ngữ nguồn cụ thể) |
| `GET` | `/requests/{id}/status` | Kiểm tra & đồng bộ trạng thái batch job dịch tài liệu |
| `GET` | `/requests/{id}/download-url` | Cấp S3 Presigned GET URL để tải tài liệu đã dịch |
| `GET` | `/history` | Lấy lịch sử dịch của người dùng từ DynamoDB (theo header `X-User-Id`) |

### 1.3. Danh sách tài nguyên AWS cần tạo

| Dịch vụ AWS | Tên đề xuất | Ghi chú quan trọng |
| --- | --- | --- |
| **Amazon S3 (Tài liệu)** | `aws-doc-translator-docs-<masv>` | Tên phải duy nhất toàn cầu, chữ thường; giữ **Block all public access = ON** |
| **Amazon DynamoDB** | `TranslationHistory` | Partition key: `user_id` (String), Sort key: `request_id` (String), On-demand |
| **AWS IAM** | `LabRole` (có sẵn trên Lab) | AWS Academy thường chặn tạo IAM Role mới; cần kiểm tra Trust Policy của `LabRole` |
| **AWS Lambda** | `aws-document-translator-api` | Python 3.12, Handler `lambda_function.lambda_handler`, Timeout 30s, RAM 256 MB |
| **Amazon API Gateway** | `aws-document-translator-http-api` | Loại **HTTP API**, nối 5 routes + `OPTIONS` vào Lambda |
| **Amazon S3 (Frontend)** | `aws-doc-translator-web-<masv>` | Bật Static Website Hosting (hoặc chạy local nếu Lab chặn Public Bucket) |
| **CloudWatch Logs** | `/aws/lambda/aws-document-translator-api` | Lambda tự tạo khi chạy lần đầu |

> **Lưu ý đặc thù về AWS Academy Lab:**
> - **Region**: Luôn chọn **`us-east-1` (US East - N. Virginia)** cho mọi tài nguyên để tránh lỗi phân quyền theo Region.
> - **IAM**: Không tự ý dùng tài khoản AWS cá nhân; tuyệt đối **không** hardcode Access Key / Secret Key vào mã nguồn frontend hoặc backend.
> - **Phiên Lab**: Mỗi lần bấm **Start Lab**, môi trường chạy trong khoảng 4 giờ. Tài nguyên tạo trong Lab thường được giữ lại khi dừng và khởi động lại Lab, nhưng nên kiểm tra lại sau mỗi phiên.

---

## 2. Giai đoạn 1: Khởi động AWS Academy Lab và kiểm tra môi trường

### Mục đích
Mở phiên AWS Academy Lab, xác nhận Region làm việc và kiểm tra trước các dịch vụ/quyền được cấp phép trên tài khoản Lab.

### Các bước thực hiện
1. Đăng nhập vào **AWS Academy** → mở khóa học → chọn **Modules** → mở **Cloud Web Application Builder** (hoặc Learner Lab).
2. Nhấn nút **Start Lab** (góc trên bên phải) và chờ đèn trạng thái **AWS** chuyển từ vàng sang **xanh lá (green)**.
3. Nhấn vào dòng chữ **AWS** (có chấm xanh) để mở **AWS Management Console** trong tab mới.
4. Kiểm tra góc trên bên phải AWS Console: đảm bảo Region đang chọn là **US East (N. Virginia) `us-east-1`**.
5. Mở lần lượt từng dịch vụ từ thanh tìm kiếm trên cùng để xác nhận không bị chặn quyền truy cập:
   - **S3**
   - **DynamoDB**
   - **IAM** (vào mục **Roles**, tìm xem có sẵn **`LabRole`** hay không)
   - **Lambda**
   - **Amazon Translate**
   - **API Gateway**

### Cách kiểm tra kết quả
- Đèn AWS chuyển xanh, truy cập được AWS Console ở Region `us-east-1`.
- Ghi lại **Account ID** (12 chữ số ở góc trên bên phải) và xác nhận nhìn thấy `LabRole` trong IAM → Roles.

### Lỗi thường gặp & cách khắc phục
- **Đèn Lab không xanh / báo hết thời gian**: Đợi 2–3 phút rồi tải lại trang; nếu phiên cũ hết hạn, nhấn **Start Lab** lại.
- **Báo `AccessDenied` ngay khi mở dịch vụ**: Kiểm tra lại Region góc trên bên phải đã chuyển về `us-east-1` chưa (AWS Academy thường khóa các Region khác).

---

## 3. Giai đoạn 2: Tạo và cấu hình S3 Bucket lưu tài liệu

### Mục đích
Tạo S3 Bucket để lưu tài liệu người dùng tải lên (`input/`) và kết quả dịch từ Amazon Translate (`output/`), đồng thời cấu hình CORS để trình duyệt có thể `PUT`/`GET` trực tiếp bằng Presigned URL.

### Bước 2.1: Tạo S3 Bucket
1. Đường dẫn Console: **Services → S3 → Buckets → Create bucket**.
2. Nhập thông số:
   - **AWS Region**: `US East (N. Virginia) us-east-1`
   - **Bucket type**: `General purpose`
   - **Bucket name**: `aws-doc-translator-docs-<masv>` *(chỉ chữ thường, số, dấu gạch ngang `-`; ví dụ `aws-doc-translator-docs-22110001`)*
   - **Object Ownership**: `ACLs disabled (recommended)`
   - **Block Public Access settings**: **Giữ nguyên tích chọn `Block all public access`** *(rất quan trọng: tài liệu người dùng phải riêng tư, chỉ truy cập qua Presigned URL)*.
   - Các mục còn lại giữ mặc định.
3. Nhấn **Create bucket**.

### Bước 2.2: Cấu hình S3 CORS
1. Mở bucket vừa tạo → chuyển sang tab **Permissions**.
2. Cuộn xuống mục **Cross-origin resource sharing (CORS)** → nhấn **Edit**.
3. Dán cấu hình JSON (tham khảo [aws-setup/s3-cors.json](file:///c:/TaiLieu/Cloud/aws-document-translator/aws-setup/s3-cors.json)):

```json
[
  {
    "AllowedHeaders": [
      "Content-Type"
    ],
    "AllowedMethods": [
      "PUT",
      "GET",
      "HEAD"
    ],
    "AllowedOrigins": [
      "http://localhost:3000",
      "http://127.0.0.1:3000",
      "http://localhost:5500",
      "http://127.0.0.1:5500"
    ],
    "ExposeHeaders": [
      "ETag"
    ],
    "MaxAgeSeconds": 3000
  }
]
```

> **Lưu ý:** Sau khi triển khai Frontend ở Giai đoạn 9, bạn sẽ quay lại đây **thêm URL website S3** (ví dụ `http://aws-doc-translator-web-<masv>.s3-website-us-east-1.amazonaws.com`) vào mảng `AllowedOrigins`.

4. Nhấn **Save changes**.

### Cách kiểm tra kết quả
- Bucket xuất hiện trong danh sách S3 ở Region `us-east-1`.
- Trong tab **Permissions**, mục **CORS** hiển thị đúng JSON vừa lưu và **Block all public access** là `On`.

### Lỗi thường gặp & cách khắc phục
- **Bucket with the same name already exists**: Tên S3 bucket là duy nhất toàn cầu → thêm mã sinh viên hoặc số ngẫu nhiên vào cuối tên.
- **CORS JSON syntax error**: Không được có dấu phẩy thừa ở phần tử cuối cùng của mảng JSON.

---

## 4. Giai đoạn 3: Tạo và cấu hình DynamoDB Table

### Mục đích
Tạo bảng `TranslationHistory` lưu toàn bộ yêu cầu dịch văn bản, dịch tài liệu, trạng thái xử lý và kết quả (theo [aws-setup/dynamodb-schema.md](file:///c:/TaiLieu/Cloud/aws-document-translator/aws-setup/dynamodb-schema.md)).

### Các bước thực hiện
1. Đường dẫn Console: **Services → DynamoDB → Tables → Create table**.
2. Nhập thông số chính xác (phân biệt chữ hoa/thường):
   - **Table name**: `TranslationHistory`
   - **Partition key**: `user_id` — kiểu **String**
   - **Sort key**: `request_id` — kiểu **String**
   - **Table settings**: chọn **Customize settings**
   - **Read/write capacity settings**: chọn **On-demand** *(tương ứng `PAY_PER_REQUEST`, không cần ước lượng RCU/WCU)*.
   - Các mục còn lại giữ mặc định.
3. Nhấn **Create table** và chờ trạng thái chuyển từ `Creating` sang **`Active`**.

### Cách kiểm tra kết quả
- Bảng `TranslationHistory` có trạng thái **`Active`**.
- Vào bảng → tab **Overview** xác nhận:
  - Partition key: `user_id (String)`
  - Sort key: `request_id (String)`

### Lỗi thường gặp & cách khắc phục
- **Sai tên key (VD: `userId` thay vì `user_id`)**: DynamoDB không cho đổi khóa chính sau khi tạo. Nếu tạo sai, xóa bảng và tạo lại đúng `user_id` và `request_id`.

---

## 5. Giai đoạn 4: Kiểm tra và cấu hình IAM Role & Permissions

### Mục đích
Xác định 2 quyền cốt lõi của hệ thống trong giới hạn quyền của AWS Academy Lab:
1. **Execution Role cho AWS Lambda**: quyền truy cập S3 (`input/*`, `output/*`), DynamoDB (`TranslationHistory`), Amazon Translate (`TranslateText`, `StartTextTranslationJob`, `DescribeTextTranslationJob`, `StopTextTranslationJob`), Comprehend (`DetectDominantLanguage` cho chế độ `auto`), `iam:PassRole` và CloudWatch Logs.
2. **Data Access Role cho Amazon Translate (`TRANSLATE_ROLE_ARN`)**: role có **Trust relationship** cho phép `translate.amazonaws.com` giả danh để đọc `input/*` và ghi `output/*` trên S3.

### Bước 4.1: Kiểm tra `LabRole` có sẵn trên AWS Academy Lab
1. Đường dẫn Console: **Services → IAM → Roles**.
2. Tìm và mở **`LabRole`**.
3. **Sao chép `ARN`** của `LabRole` (có dạng `arn:aws:iam::<ACCOUNT_ID>:role/LabRole`) và lưu ra ghi chú.
4. Kiểm tra tab **Permissions** của `LabRole`: xem các policy đã gắn (thường AWS Academy gắn policy rộng cho S3, DynamoDB, Translate, CloudWatch, PassRole).
5. Kiểm tra tab **Trust relationships** của `LabRole`:
   - Xem trong phần `Service` đã có `"lambda.amazonaws.com"` và `"translate.amazonaws.com"` chưa.

### Bước 4.2: Xử lý theo 2 tình huống thực tế của AWS Academy Lab

- **Tình huống A (Phổ biến nhất trên AWS Academy Lab — không có quyền `iam:CreateRole`)**:
  - Dùng **`LabRole`** làm Execution Role cho Lambda.
  - Dùng chính ARN của **`LabRole`** làm giá trị cho biến môi trường `TRANSLATE_ROLE_ARN` (nếu Trust Policy của `LabRole` đã bao gồm `translate.amazonaws.com`).
  - *Nếu Trust Policy của `LabRole` không có `translate.amazonaws.com` và Lab chặn chỉnh sửa IAM*: chức năng **Dịch văn bản** và **Lịch sử DynamoDB** vẫn hoạt động 100%, còn **Batch Document Translation** sẽ báo lỗi `InvalidParameterValueException / AccessDenied` khi gọi `StartTextTranslationJob`. Hãy ghi nhận giới hạn IAM này vào báo cáo đồ án (đây là giới hạn kỹ thuật của môi trường AWS Academy Lab, không phải lỗi code).

- **Tình huống B (Nếu tài khoản Lab cho phép tạo IAM Role)**:
  - Tạo Role 1 (cho Lambda) dựa trên mẫu [aws-setup/iam-policy.json](file:///c:/TaiLieu/Cloud/aws-document-translator/aws-setup/iam-policy.json) (thay `YOUR_BUCKET_NAME`, `YOUR_ACCOUNT_ID`, `YOUR_LAMBDA_FUNCTION_NAME`, `YOUR_TRANSLATE_ROLE_NAME` và bổ sung `"comprehend:DetectDominantLanguage"` trong mục `TranslateAccess`).
  - Tạo Role 2 (cho Amazon Translate) với Trust Policy cho `translate.amazonaws.com` và quyền `s3:GetObject`, `s3:PutObject`, `s3:ListBucket` trên bucket tài liệu.

### Cách kiểm tra kết quả
- Đã có sẵn **Lambda Role ARN** và **`TRANSLATE_ROLE_ARN`** (ghi ra Notepad để dùng ở Giai đoạn 5).

---

## 6. Giai đoạn 5: Đóng gói Backend & Triển khai AWS Lambda

### Mục đích
Đóng gói toàn bộ mã nguồn trong `backend/` thành tệp `.zip` đúng cấu trúc import của Python, triển khai lên AWS Lambda, cấu hình biến môi trường và gắn S3 Event Trigger cho prefix `input/`.

### Bước 5.1: Đóng gói tệp ZIP cho Backend (trên máy tính cá nhân)

> **Cảnh báo cấu trúc ZIP rất quan trọng:**
> Khi giải nén tệp `.zip`, file `lambda_function.py` và các thư mục `models/`, `services/`, `utils/` phải nằm **ngay ở thư mục gốc của file ZIP**, KHÔNG nằm bên trong thư mục con `backend/`.

**Trên Windows PowerShell** (mở tại thư mục gốc repository `aws-document-translator`):
```powershell
Remove-Item -Force -ErrorAction SilentlyContinue backend-deploy.zip
Compress-Archive -Path backend\lambda_function.py, backend\models, backend\services, backend\utils -DestinationPath backend-deploy.zip
```

**Trên macOS / Linux:**
```bash
rm -f backend-deploy.zip
cd backend && zip -r ../backend-deploy.zip lambda_function.py models services utils -x "*/__pycache__/*" && cd ..
```

*(Kiểm tra lại bằng cách mở `backend-deploy.zip`: thấy ngay `lambda_function.py`, `models/`, `services/`, `utils/` ở cấp ngoài cùng).*

### Bước 5.2: Tạo AWS Lambda Function
1. Đường dẫn Console: **Services → Lambda → Functions → Create function**.
2. Chọn **Author from scratch** và nhập:
   - **Function name**: `aws-document-translator-api`
   - **Runtime**: **`Python 3.12`**
   - **Architecture**: `x86_64`
   - Mở rộng mục **Change default execution role**:
     - Chọn **Use an existing role**
     - **Existing role**: chọn **`LabRole`** (hoặc Role Lambda bạn tạo ở Giai đoạn 4).
3. Nhấn **Create function**.

### Bước 5.3: Upload mã nguồn ZIP
1. Trong trang chi tiết hàm `aws-document-translator-api` → tab **Code**.
2. Nhấn nút **Upload from** → chọn **`.zip file`** → chọn `backend-deploy.zip` → nhấn **Save**.
3. Chờ tải lên xong, kiểm tra cây thư mục bên trái phải thấy `lambda_function.py`, `models/`, `services/`, `utils/`.

### Bước 5.4: Cấu hình Handler, Timeout và Memory
1. Chuyển sang tab **Configuration**:
   - **General configuration → Edit**:
     - **Memory**: `256 MB`
     - **Timeout**: `0 min 30 sec` *(tránh timeout khi dịch văn bản dài hoặc truy vấn AWS)*.
     - Nhấn **Save**.
2. Quay lại tab **Code** → cuộn xuống mục **Runtime settings → Edit**:
   - **Handler**: đảm bảo đúng là **`lambda_function.lambda_handler`**.
   - Nhấn **Save**.

### Bước 5.5: Thiết lập Environment Variables
1. Tab **Configuration → Environment variables → Edit**.
2. Thêm các biến sau (khớp [backend/utils/aws_config.py](file:///c:/TaiLieu/Cloud/aws-document-translator/backend/utils/aws_config.py) và [backend/utils/response_helper.py](file:///c:/TaiLieu/Cloud/aws-document-translator/backend/utils/response_helper.py)):

| Key | Value |
| --- | --- |
| `S3_BUCKET` | `aws-doc-translator-docs-<masv>` *(tên bucket tạo ở Giai đoạn 2)* |
| `DYNAMODB_TABLE` | `TranslationHistory` |
| `TRANSLATE_ROLE_ARN` | `arn:aws:iam::<ACCOUNT_ID>:role/LabRole` *(ARN lấy ở Giai đoạn 4)* |
| `CORS_ORIGIN` | `*` *(sẽ cập nhật lại thành URL frontend sau nếu muốn)* |

> *(Không cần thêm `AWS_REGION` vì Lambda tự động cung cấp biến `AWS_REGION` theo vùng triển khai).*

3. Nhấn **Save**.

### Bước 5.6: Cấu hình S3 Event Trigger (chỉ cho prefix `input/`)
1. Trong trang Lambda `aws-document-translator-api` → phần sơ đồ **Function overview** → nhấn **+ Add trigger**.
2. Chọn nguồn **S3** và nhập:
   - **Bucket**: chọn `aws-doc-translator-docs-<masv>`
   - **Event types**: giữ **`All object create events`** (hoặc chỉ chọn `PUT`)
   - **Prefix**: **`input/`** *(BẮT BUỘC nhập đúng `input/` — nếu để trống, file kết quả ghi vào `output/` sẽ kích hoạt lại Lambda gây vòng lặp vô hạn!)*
   - **Suffix**: để trống
   - Tích chọn ô xác nhận **Recursive invocation** (cam kết đã tách `input/` và `output/`).
3. Nhấn **Add**.

### Cách kiểm tra kết quả (Test trực tiếp Lambda trên Console)
1. Chuyển sang tab **Test** trong Lambda.
2. Tạo Test Event mới đặt tên `test-translate-text`, dán nội dung từ [tests/event-api-text.json](file:///c:/TaiLieu/Cloud/aws-document-translator/tests/event-api-text.json) rồi nhấn **Test**.
3. Kết quả mong đợi:
   - `statusCode: 200`
   - `body` chứa `"success": true` và bản dịch tiếng Việt thật từ Amazon Translate.
4. Vào **DynamoDB → Tables → TranslationHistory → Explore table items**: xác nhận đã có 1 bản ghi mới được lưu!

### Lỗi thường gặp & cách khắc phục
- **`Unable to import module 'lambda_function'`**: Do nén nhầm cả thư mục `backend/` vào trong file ZIP → đóng gói lại đúng lệnh ở Bước 5.1.
- **`AccessDeniedException` khi gọi `TranslateText` hoặc `DynamoDB`**: Kiểm tra lại Execution Role của Lambda và Region `us-east-1`.

---

## 7. Giai đoạn 6: Kiểm tra và cấu hình Amazon Translate

### Mục đích
Amazon Translate là dịch vụ managed (không cần tạo server), nhưng cần xác nhận tài khoản AWS Academy Lab được phép gọi cả:
- **Dịch văn bản (`TranslateText`)** với nguồn cụ thể (VD: `en` → `vi`) và nguồn tự động (`auto` → `vi`).
- **Dịch tài liệu bất đồng bộ (`StartTextTranslationJob`)** đọc từ S3 `input/` và ghi ra `output/`.

### Các bước kiểm tra
1. **Kiểm tra chế độ `auto` (tự động nhận diện ngôn ngữ)**:
   - Trong Lambda → tab **Test**, sửa `"source_language": "en"` thành `"source_language": "auto"` trong test event rồi bấm **Test**.
   - Nếu thành công (`statusCode: 200`): `LabRole` đã có đủ quyền `translate:TranslateText` và `comprehend:DetectDominantLanguage`.
   - Nếu lỗi `AccessDenied` liên quan đến `comprehend:DetectDominantLanguage`: khi dùng tab Dịch văn bản, chọn ngôn ngữ nguồn cụ thể thay cho "Tự động nhận diện".
2. **Kiểm tra bảng điều khiển Amazon Translate**:
   - Đường dẫn Console: **Services → Amazon Translate → Batch translation**.
   - Sau này khi test upload tài liệu ở Giai đoạn 11, các job `doc-translate-...` sẽ xuất hiện tại đây kèm trạng thái (`Submitted`, `In progress`, `Completed`, `Failed`) và thông báo lỗi chi tiết nếu có.

---

## 8. Giai đoạn 7: Tạo API Gateway và kết nối Lambda

### Mục đích
Tạo cổng HTTP công khai (HTTPS) để trình duyệt gọi vào 5 API của hàm Lambda `aws-document-translator-api`. Backend đã hỗ trợ sẵn cả **HTTP API (v2)** và **REST API (v1)**; nên dùng **HTTP API** vì gọn nhẹ, nhanh và cấu hình CORS trực quan.

### Bước 7.1: Tạo HTTP API
1. Đường dẫn Console: **Services → API Gateway → Create API**.
2. Ở mục **HTTP API**, nhấn **Build**.
3. **Bước 1 (Create and configure integrations)**:
   - Nhấn **Add integration** → chọn **Lambda**.
   - **Lambda function**: chọn `aws-document-translator-api` (`us-east-1`).
   - **API name**: `aws-document-translator-http-api`.
   - Nhấn **Next**.
4. **Bước 2 (Configure routes)**: Thêm đủ **5 routes** (đều chọn Integration target là `aws-document-translator-api`):
   - `POST` — `/translate-text`
   - `POST` — `/documents/upload-url`
   - `GET` — `/requests/{id}/status`
   - `GET` — `/requests/{id}/download-url`
   - `GET` — `/history`
   - Nhấn **Next**.
5. **Bước 3 (Define stages)**:
   - **Stage name**: giữ `$default` (hoặc đặt `dev`), bật **Auto-deploy = Enabled**.
   - Nhấn **Next** → kiểm tra lại và nhấn **Create**.

### Bước 7.2: Lấy Invoke URL
1. Vào API vừa tạo → mục **Stages** (menu trái) → chọn `$default` (hoặc `dev`).
2. Sao chép **Invoke URL** (ví dụ: `https://abc123xyz.execute-api.us-east-1.amazonaws.com` hoặc có `/dev` ở cuối — **lưu ý không để dấu `/` ở cuối**).

### Cách kiểm tra kết quả (Kiểm thử API từ máy tính)
Chạy lệnh sau trên PowerShell (thay `<INVOKE_URL>` bằng URL thật của bạn):

```powershell
# Kiểm tra GET /history
Invoke-RestMethod -Method Get -Uri "<INVOKE_URL>/history" -Headers @{ "X-User-Id" = "test-user" }

# Kiểm tra POST /translate-text
$body = @{ text = "Hello AWS Cloud"; source_language = "en"; target_language = "vi" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "<INVOKE_URL>/translate-text" -ContentType "application/json" -Headers @{ "X-User-Id" = "test-user" } -Body $body
```

- Kết quả mong đợi: trả về JSON `{ success: True, message: "Success", data: { ... } }`.

### Lỗi thường gặp & cách khắc phục
- **HTTP 404 `{"message": "Not Found"}`**: Kiểm tra lại chính tả 5 routes ở API Gateway hoặc quên thêm `/dev` nếu bạn dùng stage `dev`.
- **HTTP 500 `Internal Server Error`**: Mở CloudWatch Logs của Lambda để xem chi tiết traceback.

---

## 9. Giai đoạn 8: Cấu hình và xác minh CORS

### Mục đích
Cho phép trình duyệt (chạy từ `localhost` hoặc S3 Static Website) gửi request `GET`/`POST`/`OPTIONS` kèm header `Content-Type` và `X-User-Id` tới API Gateway, và gửi `PUT`/`GET` tới S3 Bucket mà không bị trình duyệt chặn CORS.

### Bước 8.1: Cấu hình CORS trên API Gateway (HTTP API)
1. Đường dẫn Console: **API Gateway → chọn `aws-document-translator-http-api` → Develop → CORS → Configure**.
2. Nhập chính xác các giá trị:
   - **Access-Control-Allow-Origin**: `*` *(hoặc nhập cụ thể `http://localhost:5500` và URL S3 Website sau Giai đoạn 9)*
   - **Access-Control-Allow-Headers**: thêm từng giá trị:
     - `content-type`
     - `authorization`
     - `x-user-id`
   - **Access-Control-Allow-Methods**: tích chọn `GET`, `POST`, `PUT`, `OPTIONS`
   - **Access-Control-Max-Age**: `300`
3. Nhấn **Save**. *(Do bật Auto-deploy, thay đổi có hiệu lực ngay).*

### Bước 8.2: Kiểm tra S3 CORS
- Đảm bảo bucket tài liệu `aws-doc-translator-docs-<masv>` đã cấu hình CORS ở Giai đoạn 2 với `AllowedMethods`: `PUT`, `GET`, `HEAD` và `AllowedHeaders`: `Content-Type`.

### Cách kiểm tra kết quả
Mở PowerShell kiểm tra preflight `OPTIONS`:
```powershell
Invoke-WebRequest -Method Options -Uri "<INVOKE_URL>/translate-text" -Headers @{
  "Origin" = "http://localhost:5500"
  "Access-Control-Request-Method" = "POST"
  "Access-Control-Request-Headers" = "content-type,x-user-id"
} | Select-Object StatusCode, Headers
```
- Phản hồi `StatusCode: 200` hoặc `204` và có `Access-Control-Allow-Origin`, `Access-Control-Allow-Headers` chứa `x-user-id`.

---

## 10. Giai đoạn 9: Triển khai Frontend

### Mục đích
Đưa 5 tệp tĩnh trong thư mục `frontend/` (`index.html`, `style.css`, `config.js`, `api.js`, `app.js`) lên Internet để sử dụng như ứng dụng web thực tế.

### Phương án 1 (Khuyên dùng): S3 Static Website Hosting
1. Đường dẫn Console: **Services → S3 → Create bucket**:
   - **Region**: `us-east-1`
   - **Bucket name**: `aws-doc-translator-web-<masv>`
   - **Block Public Access**: **Bỏ tích** `Block all public access` và tích ô xác nhận bên dưới *(chỉ mở công khai cho bucket chứa HTML/CSS/JS frontend, tuyệt đối không mở cho bucket tài liệu!)*.
   - Nhấn **Create bucket**.
2. Mở bucket `aws-doc-translator-web-<masv>` → tab **Properties**:
   - Cuộn xuống cuối cùng mục **Static website hosting → Edit**:
     - Chọn **Enable**
     - **Hosting type**: `Host a static website`
     - **Index document**: `index.html`
     - **Error document**: `index.html`
   - Nhấn **Save changes**.
   - Sao chép **Bucket website endpoint** (có dạng `http://aws-doc-translator-web-<masv>.s3-website-us-east-1.amazonaws.com`).
3. Chuyển sang tab **Permissions → Bucket policy → Edit**, dán policy sau (thay `<TEN_BUCKET_WEB>`):

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "PublicReadFrontend",
      "Effect": "Allow",
      "Principal": "*",
      "Action": "s3:GetObject",
      "Resource": "arn:aws:s3:::<TEN_BUCKET_WEB>/*"
    }
  ]
}
```
Nhấn **Save changes**.

> **Phương án dự phòng nếu AWS Academy Lab chặn Public Bucket Policy (`AccessDenied`):**
> Bạn vẫn có thể chạy Frontend ngay trên máy cá nhân và kết nối thẳng vào Backend AWS thật bằng lệnh:
> ```powershell
> python -m http.server 5500 --directory frontend
> ```
> Sau đó mở trình duyệt tại `http://localhost:5500`.

---

## 11. Giai đoạn 10: Kết nối Frontend với Backend

### Mục đích
Gắn `API_BASE_URL` vào file cấu hình tập trung của frontend, tải frontend lên S3 và cập nhật S3 CORS để cho phép upload/download từ domain website mới.

### Bước 10.1: Cấu hình `API_BASE_URL`
Mở tệp [frontend/config.js](file:///c:/TaiLieu/Cloud/aws-document-translator/frontend/config.js) và cập nhật `API_BASE_URL` bằng **Invoke URL** lấy ở Giai đoạn 7 (không có dấu `/` ở cuối):

```javascript
window.APP_CONFIG = Object.freeze({
  API_BASE_URL: "https://<api-id>.execute-api.us-east-1.amazonaws.com",
  // ... giữ nguyên các thông số còn lại
});
```

### Bước 10.2: Upload Frontend lên S3 Website Bucket
1. Mở bucket `aws-doc-translator-web-<masv>` → tab **Objects → Upload**.
2. Chọn đủ **5 file** trong thư mục `frontend/`:
   - `index.html`
   - `style.css`
   - `config.js`
   - `api.js`
   - `app.js`
3. Nhấn **Upload**.

### Bước 10.3: Cập nhật `AllowedOrigins` trong S3 CORS của Bucket tài liệu
1. Quay lại bucket tài liệu **`aws-doc-translator-docs-<masv>` → Permissions → CORS → Edit**.
2. Thêm URL website S3 (không có `/` ở cuối) vào `AllowedOrigins`, ví dụ:
   `"http://aws-doc-translator-web-<masv>.s3-website-us-east-1.amazonaws.com"`
3. Nhấn **Save changes**.

### Cách kiểm tra kết quả
- Mở trình duyệt truy cập **Bucket website endpoint** (hoặc `http://localhost:5500`).
- Mở **DevTools (F12) → tab Network & Console**: xác nhận tải đủ `style.css`, `config.js`, `api.js`, `app.js` (HTTP 200) và request `GET /history` đầu tiên trả về HTTP 200 (không bị lỗi đỏ CORS).

---

## 12. Giai đoạn 11: Kiểm thử toàn bộ ứng dụng

Phân biệt rõ 3 mức độ kiểm thử để trình bày thuyết phục khi báo cáo đồ án:
- **Kiểm thử Local**: Kiểm tra cú pháp JS, giao diện và logic tích hợp với dịch vụ giả lập trước khi đẩy lên AWS.
- **Kiểm thử API**: Kiểm tra trực tiếp từng endpoint trên API Gateway bằng PowerShell/`curl` hoặc Lambda Test Event.
- **Kiểm thử End-to-End trên AWS thực tế**: Thao tác đầy đủ trên trình duyệt đã kết nối AWS thật theo danh sách dưới đây.

### Kịch bản kiểm thử thực tế trên trình duyệt

| STT | Chức năng | Thao tác thực hiện | Kết quả mong đợi |
| --- | --- | --- | --- |
| 1 | **Dịch văn bản (ngôn ngữ cụ thể)** | Tab *Dịch văn bản*: chọn `Tiếng Anh → Tiếng Việt`, nhập câu tiếng Anh, bấm **Dịch văn bản** | Hiện loading, trả bản dịch thật từ Amazon Translate, bật nút **Sao chép**, thống kê *Từ đã dịch* tăng lên |
| 2 | **Dịch văn bản (`auto`)** | Chọn nguồn `Tự động nhận diện`, nhập tiếng Nhật/Anh, bấm **Dịch văn bản** | Trả bản dịch chính xác (hoặc báo lỗi rõ nếu Lab không cấp quyền Comprehend) |
| 3 | **Sao chép & Xóa** | Bấm **Sao chép**, dán thử vào Notepad; bấm **Xóa tất cả** | Sao chép đúng bản dịch; giao diện khôi phục sạch sẽ |
| 4 | **Upload & Dịch tài liệu** | Tab *Dịch tài liệu*: chọn `Tiếng Việt → Tiếng Anh` (xác nhận không có mục `auto`), chọn 1 tệp `.txt` hoặc `.docx` nhỏ (< 1 MB), bấm **Tải lên và dịch** | Thanh tiến trình upload S3 chạy đến 100%, trạng thái chuyển dần `Chờ tải lên` → `Đã tải lên` → `Đã gửi dịch` → `Đang dịch` → `Hoàn tất` *(batch job của Amazon Translate thường mất 2–5 phút)* |
| 5 | **Tải tài liệu đã dịch** | Khi trạng thái là `Hoàn tất`, bấm **Tải bản dịch** | Trình duyệt tải về tệp thật (VD: `en.<tên-tệp>`), mở lên thấy nội dung đã được dịch |
| 6 | **Lịch sử dịch (DynamoDB)** | Chuyển sang tab *Lịch sử dịch*, bấm **F5 (tải lại trang)** | Dữ liệu lịch sử vẫn còn nguyên (lấy từ DynamoDB), đúng thời gian, loại, nội dung, trạng thái và nút **Tải xuống** hoạt động cho cả Văn bản lẫn Tài liệu |
| 7 | **Kiểm tra lỗi & dữ liệu sai** | Thử: (a) để trống văn bản, (b) chọn nguồn = đích, (c) chọn tệp `.pdf` hoặc tệp > 10 MB | Hiển thị thông báo lỗi tiếng Việt rõ ràng, không gửi request thừa, ứng dụng không bị treo |

---

## 13. Kiểm tra CloudWatch Logs, Dọn dẹp tài nguyên & Chuẩn bị báo cáo

### 13.1. Kiểm tra CloudWatch Logs khi cần gỡ lỗi
1. Đường dẫn Console: **Services → CloudWatch → Logs → Log groups**.
2. Mở `/aws/lambda/aws-document-translator-api`.
3. Chọn **Log stream** mới nhất để xem:
   - Log request API và lỗi validation/runtime.
   - Log sự kiện S3 trigger (`Đã tạo job dịch tài liệu <job_id>...`) hoặc lỗi `StartTextTranslationJob`.

### 13.2. Rà soát tài nguyên & quyền IAM
- **S3 Document Bucket**: Kiểm tra 2 thư mục `input/<user_id>/<request_id>/` và `output/<user_id>/<request_id>/` đã có file gốc và file dịch.
- **DynamoDB**: Kiểm tra bảng `TranslationHistory` lưu đủ các trường (`status = COMPLETED`, `translated_text` hoặc `translated_s3_key`).
- **IAM**: Đảm bảo không có khóa bảo mật (Access Key / Secret Key) nào bị commit lên Git hoặc đưa vào thư mục `frontend/`.

### 13.3. Dọn dẹp tài nguyên sau khi hoàn tất môn học (nếu cần)
1. **Xóa tệp trong 2 S3 Bucket** (`Empty` bucket) rồi mới **Delete bucket**.
2. **Xóa API** trong API Gateway.
3. **Xóa Lambda Function** `aws-document-translator-api`.
4. **Xóa DynamoDB Table** `TranslationHistory`.
5. **Xóa Log Group** `/aws/lambda/aws-document-translator-api` trong CloudWatch.
*(Không xóa `LabRole` mặc định của AWS Academy).*

### 13.4. Gợi ý nội dung báo cáo & thuyết trình đồ án
1. **Bài toán & Kiến trúc Serverless**: Trình bày sơ đồ kiến trúc ở Mục 1.1; giải thích vì sao dùng **Presigned URL** (upload/download trực tiếp S3, không đi qua giới hạn payload 6 MB của Lambda / 10 MB của API Gateway) và **Event-driven** (S3 trigger prefix `input/`).
2. **Mô hình dữ liệu DynamoDB**: Giải thích thiết kế khóa chính `(user_id, request_id)` cho truy vấn lịch sử theo người dùng không cần Scan toàn bảng.
3. **Demo trực tiếp 3 luồng**: Dịch văn bản đồng bộ → Dịch tài liệu bất đồng bộ (kèm màn hình S3 `input/` & `output/` và Amazon Translate Batch Job) → Tải lại trang kiểm chứng lịch sử lưu trên DynamoDB.
4. **Bảo mật & Giới hạn môi trường AWS Academy Lab**: Trình bày cách không lộ credentials ở frontend, tách bucket public (web) với bucket private (tài liệu), cấu hình CORS chặt chẽ, và các giới hạn IAM/Region đã xử lý trong môi trường Lab.
