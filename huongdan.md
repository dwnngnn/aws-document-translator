# HƯỚNG DẪN TRIỂN KHAI AWS DOCUMENT TRANSLATOR TRÊN AWS ACADEMY LAB (NHÓM 4)

Tài liệu này hướng dẫn chi tiết từng bước triển khai hoàn chỉnh ứng dụng **AWS Document Translator** (Frontend + Backend Serverless + Azure AI Translator, hỗ trợ **15 ngôn ngữ** và chế độ **`auto` tự động nhận diện** cho cả dịch văn bản lẫn dịch tài liệu) trên môi trường **AWS Academy Lab**, đã được cập nhật toàn bộ kinh nghiệm xử lý lỗi thực tế gặp phải trong quá trình triển khai của **Nhóm 4**.

> **Cách đọc tài liệu cho người triển khai mới:**
> Toàn bộ các tên tài nguyên có thể thay đổi theo từng phiên Lab / từng người đều được viết dưới dạng **`<TÊN_BIẾN>`** kèm giá trị thực tế mẫu của Nhóm 4 trong ngoặc đơn. Trước khi làm, hãy ghi sẵn danh sách ở **Mục 1.3** ra Notepad rồi thay đúng tên của bạn vào từng bước để tránh nhầm lẫn (đặc biệt là nhầm giữa bucket **Tài liệu** và bucket **Web**).

---

## MỤC LỤC

1. [Tổng quan kiến trúc & Tài nguyên cần dùng](#1-tổng-quan-kiến-trúc--tài-nguyên-cần-dùng)
2. [Giai đoạn 1: Khởi động AWS Academy Lab và kiểm tra môi trường](#2-giai-đoạn-1-khởi-động-aws-academy-lab-và-kiểm-tra-môi-trường)
3. [Giai đoạn 2: Tạo và cấu hình S3 Bucket lưu tài liệu](#3-giai-đoạn-2-tạo-và-cấu-hình-s3-bucket-lưu-tài-liệu)
4. [Giai đoạn 3: Tạo (hoặc tạo lại) bảng DynamoDB](#4-giai-đoạn-3-tạo-hoặc-tạo-lại-bảng-dynamodb)
5. [Giai đoạn 4: Kiểm tra và lấy `LabRole` có sẵn của AWS Academy](#5-giai-đoạn-4-kiểm-tra-và-lấy-labrole-có-sẵn-của-aws-academy)
6. [Giai đoạn 5: Đóng gói Backend & Triển khai AWS Lambda (Python 3.12)](#6-giai-đoạn-5-đóng-gói-backend--triển-khai-aws-lambda-python-312)
7. [Giai đoạn 6: Cấu hình và kiểm tra kết nối Azure AI Translator API](#7-giai-đoạn-6-cấu-hình-và-kiểm-tra-kết-nối-azure-ai-translator-api)
8. [Giai đoạn 7: Tạo API Gateway và kết nối Lambda](#8-giai-đoạn-7-tạo-api-gateway-và-kết-nối-lambda)
9. [Giai đoạn 8: Cấu hình và xác minh CORS](#9-giai-đoạn-8-cấu-hình-và-xác-minh-cors)
10. [Giai đoạn 9: Triển khai Frontend](#10-giai-đoạn-9-triển-khai-frontend)
11. [Giai đoạn 10: Kết nối Frontend với Backend](#11-giai-đoạn-10-kết-nối-frontend-với-backend)
12. [Giai đoạn 11: Kiểm thử toàn bộ ứng dụng](#12-giai-đoạn-11-kiểm-thử-toàn-bộ-ứng-dụng)
13. [Kiểm tra CloudWatch Logs, Dọn dẹp tài nguyên & Chuẩn bị báo cáo](#13-kiểm-tra-cloudwatch-logs-dọn-dẹp-tài-nguyên--chuẩn-bị-báo-cáo)
14. [Phụ lục: Bảng tổng hợp các lỗi phân quyền thực tế trên AWS Academy Lab](#14-phụ-lục-bảng-tổng-hợp-các-lỗi-phân-quyền-thực-tế-trên-aws-academy-lab)

---

## 1. Tổng quan kiến trúc & Tài nguyên cần dùng

### 1.1. Sơ đồ kiến trúc triển khai

```mermaid
flowchart LR
    User["Trình duyệt người dùng"]
    S3Web["Amazon S3 (Public)<br/>&lt;WEB_BUCKET&gt;<br/>(Static Website Hosting)"]
    APIGW["Amazon API Gateway<br/>&lt;API_NAME&gt;<br/>(HTTP API)"]
    Lambda["AWS Lambda<br/>&lt;LAMBDA_NAME&gt;<br/>(Python 3.12)"]
    S3Doc["Amazon S3 (Private)<br/>&lt;DOCS_BUCKET&gt;<br/>(input/ & output/)"]
    AzureTranslate["Azure AI Translator<br/>(Text & Document Translation API - eastasia)"]
    DDB["Amazon DynamoDB<br/>&lt;DYNAMODB_TABLE&gt;"]
    CW["Amazon CloudWatch Logs"]

    User -- "1. Tải giao diện web" --> S3Web
    User -- "2. Gọi 5 API (HTTPS + CORS)" --> APIGW --> Lambda
    User -- "3. PUT tệp (Presigned URL)" --> S3Doc
    S3Doc -- "4. S3 Event (chỉ prefix input/)" --> Lambda
    Lambda -- "HTTPS REST API (Text Translation)" --> AzureTranslate
    Lambda -- "1. Đọc file từ S3 input/" --> S3Doc
    Lambda -- "2. Gửi dịch qua Azure Document/Text API" --> AzureTranslate
    Lambda -- "3. Ghi file kết quả vào S3 output/" --> S3Doc
    Lambda -- "Put / Get / Query / Update" --> DDB
    User -- "5. GET tệp đã dịch (Presigned URL)" --> S3Doc
    Lambda --> CW
```

### 1.2. Các API Backend hiện có (`backend/lambda_function.py`)

| Phương thức | Đường dẫn | Chức năng |
| --- | --- | --- |
| `POST` | `/translate-text` | Dịch văn bản đồng bộ qua Azure AI Translator (tối đa 5.000 ký tự, hỗ trợ **15 ngôn ngữ** + `auto`) |
| `POST` | `/documents/upload-url` | Tạo yêu cầu dịch tài liệu và cấp S3 Presigned PUT URL (hỗ trợ cả `auto` — nhận diện ngôn ngữ tự động của Azure — hoặc 1 trong 15 ngôn ngữ nguồn cụ thể) |
| `GET` | `/requests/{id}/status` | Kiểm tra & đồng bộ trạng thái xử lý dịch tài liệu từ DynamoDB |
| `GET` | `/requests/{id}/download-url` | Cấp S3 Presigned GET URL để tải tài liệu đã dịch |
| `GET` | `/history` | Lấy lịch sử dịch của người dùng từ DynamoDB (theo header `X-User-Id`) |

**15 ngôn ngữ được hỗ trợ**: `vi`, `en`, `ja`, `ko`, `zh`, `fr`, `de`, `es`, `th`, `id`, `ru`, `it`, `pt`, `ar`, `hi` (cùng chế độ `auto` tự động nhận diện ngôn ngữ nguồn).

### 1.3. Bảng Quy ước tên tài nguyên & Các chỗ BẮT BUỘC thay đổi theo phiên Lab của bạn

| Biến thay thế trong hướng dẫn | Dịch vụ / Nền tảng | Giá trị mẫu thực tế (Nhóm 4) | Lưu ý khi bạn tự triển khai |
| --- | --- | --- | --- |
| `<ACCOUNT_ID>` | **AWS Account** (`us-east-1`) | `242197677613` | Lấy 12 chữ số Account ID ở góc trên bên phải AWS Console |
| `<DOCS_BUCKET>` | **Amazon S3 (Tài liệu - Private)** | `aws-doc-translator-n4` | Tên S3 phải duy nhất toàn cầu (thêm MSSV/hậu tố nếu trùng). **Giữ `Block all public access = ON`** |
| `<DYNAMODB_TABLE>` | **Amazon DynamoDB** | `TranslationHistory` | Partition key: `user_id` (`String`), Sort key: `request_id` (`String`) |
| `LabRole` | **AWS IAM Role** | `arn:aws:iam::242197677613:role/LabRole` | Có sẵn trong AWS Academy Lab, chỉ dùng làm **Execution Role cho Lambda** |
| `<LAMBDA_NAME>` | **AWS Lambda** | `aws-document-translator-api-group-4` | Runtime **`Python 3.12`**, Handler `lambda_function.lambda_handler`, Timeout `30s`, RAM `256 MB` |
| `<API_NAME>` | **Amazon API Gateway** | `aws-document-translator-http-api-group-4` | Loại **HTTP API**, nối 5 routes + bật CORS |
| `<INVOKE_URL>` | **Invoke URL của API Gateway** | `https://wmcmbs6clh.execute-api.us-east-1.amazonaws.com` | Tự sinh sau khi tạo API Gateway (lấy tại **Stages → `$default`**, **bỏ dấu `/` ở cuối**) |
| `<WEB_BUCKET>` | **Amazon S3 (Frontend - Public)** | `aws-doc-translator-web-nhom4-pb` | **Tạo bucket riêng khác `<DOCS_BUCKET>`**, bật Static Website Hosting (`index.html`) |
| `<WEB_ENDPOINT>` | **URL Website Frontend S3** | `http://aws-doc-translator-web-nhom4-pb.s3-website-us-east-1.amazonaws.com` | Lấy tại `<WEB_BUCKET>` → **Properties → Static website hosting** (cuối trang) |
| **CloudWatch Logs** | **Amazon CloudWatch** | `/aws/lambda/<LAMBDA_NAME>` | Tự động tạo khi Lambda chạy lần đầu |
| **Azure AI Translator** | **Microsoft Azure (`eastasia`)** | `aws-document-translator-api-n4` | Text Endpoint: `https://api.cognitive.microsofttranslator.com/`<br/>Document Endpoint: `https://aws-document-translator-api-n4.cognitiveservices.azure.com/` |

> **Cảnh báo quan trọng về môi trường AWS Academy Lab & Giải pháp Azure AI Translator:**
> - **Vượt qua giới hạn Amazon Translate & Amazon Comprehend**: Do môi trường AWS Academy Lab chặn quyền `translate:TranslateText`, `translate:StartTextTranslationJob`, `comprehend:DetectDominantLanguage` và khóa cứng việc gắn policy vào `LabRole` (Explicit Deny bởi SCP), Nhóm 4 đã chuyển toàn bộ tác vụ dịch thuật sang gọi **Azure AI Translator REST API** (Region `eastasia`) từ bên trong AWS Lambda. Giải pháp này vượt qua hoàn toàn rào cản thiếu quyền **Amazon Translate** và **Amazon Comprehend**, đồng thời vẫn giữ nguyên toàn bộ hạ tầng Serverless cốt lõi (S3, DynamoDB, Lambda, API Gateway, CloudWatch) trên AWS.
> - **Bắt buộc dùng `AWS Academy Learner Lab`**: Qua kiểm chứng thực tế, bài Lab *Cloud Web Application Builder* vẫn bị chặn các quyền hạ tầng cốt lõi (`dynamodb:CreateTable`, `apigateway:PUT`). Hãy sử dụng **AWS Academy Learner Lab** (hoặc tài khoản có đủ quyền S3, DynamoDB, Lambda, API Gateway).
> - **Region**: Luôn thống nhất **`us-east-1` (US East - N. Virginia)** cho mọi tài nguyên AWS và **`eastasia`** cho Azure AI Translator.
> - **Bảo mật**: Tuyệt đối không hardcode AWS Access Key / Secret Key hay `AZURE_TRANSLATOR_KEY` vào mã nguồn frontend hoặc backend. Chỉ cấu hình `AZURE_TRANSLATOR_KEY` trong **Environment Variables** của AWS Lambda và nhớ che/ẩn khóa API khi đưa lên báo cáo hoặc đẩy lên GitHub public.

---

## 2. Giai đoạn 1: Khởi động AWS Academy Lab và kiểm tra môi trường

### Mục đích
Mở đúng phiên **AWS Academy Learner Lab**, ghi lại **`<ACCOUNT_ID>`**, xác nhận Region `us-east-1` và kiểm tra trước quyền truy cập các dịch vụ.

### Các bước thực hiện
1. Đăng nhập **AWS Academy** → mở khóa học → chọn **Modules** → mở **AWS Academy Learner Lab** *(tránh dùng Cloud Web Application Builder vì bị khóa DynamoDB, Translate và API Gateway)*.
2. Nhấn **Start Lab** và chờ chấm trạng thái **AWS** chuyển sang **xanh lá (green)**.
3. Nhấn vào chữ **AWS** để mở **AWS Management Console**.
4. Ở góc trên bên phải Console:
   - Đảm bảo Region là **`US East (N. Virginia) us-east-1`**.
   - Bấm vào tên tài khoản ở góc phải, sao chép **`<ACCOUNT_ID>`** (12 chữ số, VD: `242197677613`) ra Notepad.
5. Mở kiểm tra nhanh 5 dịch vụ AWS cần dùng: **S3**, **DynamoDB**, **IAM → Roles (`LabRole`)**, **Lambda**, **API Gateway** *(không cần quyền Amazon Translate vì đã chuyển sang Azure AI Translator API)*.

### Cách kiểm tra kết quả
- Đã có **`<ACCOUNT_ID>`** (12 chữ số) và đang ở Region `us-east-1`.
- Mở được các dịch vụ trên không báo `AccessDenied`.

### Lỗi thường gặp & cách khắc phục
- **Mở dịch vụ báo `AccessDenied` ngay lập tức**: Kiểm tra lại góc phải xem đã chọn đúng `us-east-1` chưa, và xác nhận đang ở **Learner Lab** chứ không phải Project Lab bị giới hạn dịch vụ.

---

## 3. Giai đoạn 2: Tạo và cấu hình S3 Bucket lưu tài liệu

### Mục đích
Tạo S3 Bucket riêng tư **`<DOCS_BUCKET>`** (VD: `aws-doc-translator-n4`) để lưu tệp người dùng tải lên (`input/`) và kết quả dịch (`output/`), đồng thời cấu hình S3 CORS cho trình duyệt upload/download trực tiếp bằng Presigned URL.

### Bước 2.1: Tạo S3 Bucket tài liệu (`<DOCS_BUCKET>`)
1. Đường dẫn Console: **Services → S3 → Buckets → Create bucket**.
2. Nhập thông số:
   - **AWS Region**: `US East (N. Virginia) us-east-1`
   - **Bucket type**: `General purpose`
   - **Bucket name**: nhập **`<DOCS_BUCKET>`** *(VD: `aws-doc-translator-n4` — nếu báo tên đã tồn tại trên toàn cầu thì thêm hậu tố/MSSV, rồi ghi nhớ chính xác tên này)*
   - **Object Ownership**: `ACLs disabled (recommended)`
   - **Block Public Access**: **Giữ nguyên tích chọn `Block all public access`** *(tài liệu người dùng bắt buộc giữ Private)*.
3. Nhấn **Create bucket**.

### Bước 2.2: Cấu hình S3 CORS cho `<DOCS_BUCKET>`
1. Mở bucket **`<DOCS_BUCKET>`** → tab **Permissions**.
2. Cuộn xuống **tận cùng bên dưới** mục **Cross-origin resource sharing (CORS)** → nhấn **Edit**.
3. Dán JSON (khớp [aws-setup/s3-cors.json](file:///c:/TaiLieu/Cloud/aws-document-translator/aws-setup/s3-cors.json), dùng `"AllowedHeaders": ["*"]` để không bị chặn `Content-Type` hay các header `x-amz-*`):

```json
[
  {
    "AllowedHeaders": [
      "*"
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

> **Lưu ý:** Sau khi triển khai Frontend ở Giai đoạn 9, bắt buộc quay lại bước này thêm **`<WEB_ENDPOINT>`** (VD: `"http://aws-doc-translator-web-nhom4-pb.s3-website-us-east-1.amazonaws.com"`) vào `AllowedOrigins`.

4. Nhấn **Save changes**.

### Cách kiểm tra kết quả
- Bucket **`<DOCS_BUCKET>`** ở Region `us-east-1`, **Block all public access = On**, mục **CORS** lưu thành công.

### Lỗi thường gặp & cách khắc phục
- **Bucket with the same name already exists**: Thêm mã số sinh viên hoặc hậu tố riêng vào tên bucket và ghi nhớ tên **`<DOCS_BUCKET>`** mới để nhập vào biến `S3_BUCKET` ở Giai đoạn 5.

---

## 4. Giai đoạn 3: Tạo (hoặc tạo lại) bảng DynamoDB

### Mục đích
Tạo bảng **`<DYNAMODB_TABLE>`** (mặc định `TranslationHistory`) lưu toàn bộ yêu cầu dịch văn bản, dịch tài liệu, trạng thái xử lý và kết quả (theo [aws-setup/dynamodb-schema.md](file:///c:/TaiLieu/Cloud/aws-document-translator/aws-setup/dynamodb-schema.md)).

### Bước 3.1: Kiểm tra Region và xóa bảng cũ (nếu cần tạo lại)
1. Kiểm tra góc trên bên phải AWS Console đang ở **`US East (N. Virginia) us-east-1`**.
2. Đường dẫn Console: **Services → DynamoDB → Tables**.
3. Nếu đã tạo bảng trước đó bị sai tên key hoặc kiểu dữ liệu:
   - Tích chọn bảng → nhấn **Delete** → nhập `confirm` → nhấn **Delete** và đợi khoảng 15–20 giây cho bảng biến mất hoàn toàn.

### Bước 3.2: Tạo mới bảng DynamoDB
1. Nhấn **Create table**.
2. Nhập chính xác các thông số (phân biệt chữ hoa/thường):
   - **Table name**: `TranslationHistory` *(nếu đổi tên thì **bắt buộc** nhập đúng tên đó vào biến `DYNAMODB_TABLE` ở Giai đoạn 5)*
   - **Partition key**: `user_id` — kiểu **`String`**
   - **Sort key**: `request_id` — kiểu **`String`**
3. **Table settings**:
   - Chọn **`Default settings`** *(khuyên dùng trên AWS Academy Lab để tránh phát sinh quyền phụ không cần thiết; hoặc chọn **Customize settings → Capacity mode: On-demand**)*.
4. Nhấn **Create table** và chờ trạng thái chuyển từ `Creating` sang **`Active`**.

*(Tùy chọn tạo nhanh bằng AWS CLI trên CloudShell)*:
```bash
aws dynamodb create-table \
  --region us-east-1 \
  --table-name TranslationHistory \
  --attribute-definitions \
    AttributeName=user_id,AttributeType=S \
    AttributeName=request_id,AttributeType=S \
  --key-schema \
    AttributeName=user_id,KeyType=HASH \
    AttributeName=request_id,KeyType=RANGE \
  --billing-mode PAY_PER_REQUEST
```

### Cách kiểm tra kết quả
1. Bảng có trạng thái **`Active`**.
2. Vào bảng → tab **Overview**, xác nhận:
   - **Partition key**: `user_id (String)`
   - **Sort key**: `request_id (String)`
3. Nhấn **Explore table items** để xác nhận đọc được bảng bình thường.

### Lỗi thường gặp & cách khắc phục
- **Lỗi `User: arn:aws:sts::<ACCOUNT_ID>:assumed-role/voclabs/... is not authorized to perform: dynamodb:CreateTable`**:
  - Nguyên nhân: Bản Lab đang mở (ví dụ *Cloud Web Application Builder*) không cấp quyền tạo bảng DynamoDB cho tài khoản `voclabs`.
  - Khắc phục: Chuyển sang **AWS Academy Learner Lab**.
- **Lỗi `ResourceNotFoundException` khi Lambda gọi `PutItem`**:
  - Nguyên nhân: Chưa tạo bảng DynamoDB, hoặc tạo sai Region (`us-east-1`), hoặc sai tên bảng so với biến `DYNAMODB_TABLE` của Lambda.

---

## 5. Giai đoạn 4: Kiểm tra và lấy `LabRole` có sẵn của AWS Academy

### Mục đích
AWS Academy Lab đã tạo sẵn role **`LabRole`** và **khóa cứng quyền tạo/sửa IAM Role**. Với kiến trúc mới sử dụng **Azure AI Translator API**, ta **không còn cần** dùng `LabRole` làm `TRANSLATE_ROLE_ARN` cho Amazon Translate. **`LabRole` hiện tại chỉ cần đóng vai trò duy nhất là Execution Role cho AWS Lambda** (`<LAMBDA_NAME>`) để thao tác với S3, DynamoDB và CloudWatch Logs.

### Các bước thực hiện
1. Đường dẫn Console: **Services → IAM → Roles**.
2. Tìm và mở **`LabRole`**.
3. Tại mục **Summary**, kiểm tra thông tin **ARN** của `LabRole`:
   - Định dạng: `arn:aws:iam::<ACCOUNT_ID>:role/LabRole`
   - Ví dụ: `arn:aws:iam::242197677613:role/LabRole`
4. Kiểm tra tab **Permissions**:
   - Bấm dấu **`+`** bên cạnh các policy (`VocLabPolicy1/2/3`...) để xác nhận `LabRole` có các quyền phục vụ Lambda: **`s3:*`**, **`dynamodb:*`**, và **`logs:*`**.
   - **Không còn phụ thuộc** vào quyền `translate:*` hay `comprehend:*`.
5. Kiểm tra tab **Trust relationships**:
   - Xác nhận trong mảng `Service` có **`"lambda.amazonaws.com"`** (cùng `"s3.amazonaws.com"`, `"apigateway.amazonaws.com"`, `"logs.amazonaws.com"`).
   - **Không còn cần** `"translate.amazonaws.com"` trong Trust relationships.

### Cách kiểm tra kết quả
- Đã xác nhận `LabRole` tồn tại, có quyền `s3:*`, `dynamodb:*`, `logs:*` và có `"lambda.amazonaws.com"` trong Trust relationships.

### Lỗi thường gặp & cách khắc phục
- **Lỗi `Access denied for iam:AttachRolePolicy ... with an explicit deny` (cả SCP `Root` lẫn Identity-based policy)**:
  - Nguyên nhân: Hệ thống AWS Academy **khóa cứng hoàn toàn** không cho sinh viên tự gắn thêm policy (như `TranslateFullAccess`) vào `LabRole`.
  - Khắc phục: **Không cần cố gắn thêm policy bằng tay**. Vì dịch vụ dịch thuật đã chuyển sang gọi **Azure AI Translator REST API** qua HTTPS từ bên trong Lambda, `LabRole` mặc định đã đủ quyền chạy toàn bộ hệ thống.

---

## 6. Giai đoạn 5: Đóng gói Backend & Triển khai AWS Lambda (Python 3.12)

### Mục đích
Đóng gói mã nguồn `backend/` thành `backend-deploy.zip` đúng cấu trúc import, triển khai lên AWS Lambda với **Python 3.12** và `LabRole`, cấu hình 7 Environment Variables và gắn S3 Event Trigger chỉ cho prefix `input/`.

### Bước 5.1: Đóng gói `backend-deploy.zip` (trên máy tính cá nhân)

> **Lưu ý cấu trúc ZIP:** File `lambda_function.py` và 3 thư mục `models/`, `services/`, `utils/` phải nằm **ngay ở thư mục gốc của file ZIP**, KHÔNG nằm bên trong thư mục con `backend/`.
> **Khi nào cần đóng ZIP lại?** Chỉ khi bạn sửa code bên trong thư mục `backend/`. Sửa `aws-setup/s3-cors.json` hoặc các file trong `frontend/` **không cần** đóng ZIP lại.

**Windows PowerShell** (chạy tại thư mục gốc dự án `aws-document-translator` — có `$ProgressPreference = 'SilentlyContinue'` để tránh lỗi `Write-Progress: Access is denied 0x5`):
```powershell
$ProgressPreference = 'SilentlyContinue'
Remove-Item -Force -ErrorAction SilentlyContinue backend-deploy.zip
Compress-Archive -Path backend\lambda_function.py, backend\models, backend\services, backend\utils -DestinationPath backend-deploy.zip
```

**Hoặc dùng Python (nhanh nhất, tự loại bỏ `__pycache__`, chạy được trên cả Windows/macOS/Linux):**
```powershell
python -c "import os, zipfile; zf = zipfile.ZipFile('backend-deploy.zip', 'w', zipfile.ZIP_DEFLATED); zf.write('backend/lambda_function.py', 'lambda_function.py'); [zf.write(os.path.join(r, f), os.path.relpath(os.path.join(r, f), 'backend')) for d in ('models', 'services', 'utils') for r, _, fs in os.walk(os.path.join('backend', d)) if '__pycache__' not in r for f in fs if not f.endswith('.pyc')]; zf.close(); print('OK', os.path.getsize('backend-deploy.zip'))"
```

### Bước 5.2: Tạo AWS Lambda Function (`Python 3.12`)
1. Đường dẫn Console: **Services → Lambda → Functions → Create function**.
2. Chọn chế độ **`Author from scratch`**.
3. Nhập thông số:
   - **Function name**: nhập **aws-document-translator-api-group-4** *(VD: `aws-document-translator-api-group-4`)*
   - **Runtime**: chọn **`Python 3.12`** *(**KHÔNG** chọn `Python 3.15 (preview)`)*
   - **Architecture**: giữ mặc định **`x86_64`**
   - **Permissions** → bấm mở rộng **`▸ Change default execution role`**:
     - Chọn **`Use an existing role`** *(bắt buộc — nếu để mặc định "Create a new role" sẽ bị lỗi `AccessDenied` trên Lab)*
     - **Existing role**: chọn **`LabRole`**.
4. Nhấn **Create function**.

> **Lưu ý khi trong tài khoản có nhiều hàm Lambda (cũ & mới):** Không đụng vào 2 hàm hệ thống của Lab (`ModLabRole`, `MainMonitoringFunction`). Nếu trước đó đã có 1 hàm Lambda cũ (VD: `aws-document-translator-api-n4`), hãy ghi nhớ rõ tên **`<LAMBDA_NAME>`** mới để nối nhất quán cả **API Gateway** lẫn **S3 Trigger** vào đúng 1 hàm duy nhất.

### Bước 5.3: Upload `backend-deploy.zip`
1. Trong trang hàm **`<LAMBDA_NAME>`** → tab **Code**.
2. Nhấn **Upload from** → **`.zip file`** → chọn `backend-deploy.zip` → nhấn **Save**.
3. Kiểm tra cây thư mục bên trái phải thấy ngay `lambda_function.py`, `models/`, `services/`, `utils/`.

### Bước 5.4: Cấu hình Handler, Timeout và Memory
1. Tab **Code** → cuộn xuống mục **Runtime settings → Edit**:
   - **Handler**: nhập chính xác **`lambda_function.lambda_handler`** → nhấn **Save**.
2. Tab **Configuration → General configuration → Edit**:
   - **Memory**: `256 MB`
   - **Timeout**: `0 min 30 sec`
   - Nhấn **Save**.

### Bước 5.5: Thiết lập Environment Variables
1. Tab **Configuration → Environment variables → Edit**.
2. Thêm đủ **7 biến** sau *(không cần thêm `AWS_REGION` vì Lambda tự cung cấp theo vùng `us-east-1`, và đã bỏ hoàn toàn biến `TRANSLATE_ROLE_ARN`)*:

| Key | Value (thay phần `<...>` theo tài nguyên của bạn) |
| :--- | :--- |
| `S3_BUCKET` | **`<DOCS_BUCKET>`** *(VD: `aws-doc-translator-n4` — **TUYỆT ĐỐI KHÔNG** điền nhầm tên bucket Web `<WEB_BUCKET>`!)* |
| `DYNAMODB_TABLE` | **`<DYNAMODB_TABLE>`** *(mặc định: `TranslationHistory`)* |
| `CORS_ORIGIN` | `*` |
| `AZURE_TRANSLATOR_KEY` | `<AZURE_TRANSLATOR_KEY>` |
| `AZURE_TRANSLATOR_REGION` | `eastasia` |
| `AZURE_TEXT_ENDPOINT` | `https://api.cognitive.microsofttranslator.com/` |
| `AZURE_DOC_ENDPOINT` | `https://aws-document-translator-api-n4.cognitiveservices.azure.com/` |

> **Lưu ý bảo mật:** `AZURE_TRANSLATOR_KEY` chỉ được cấu hình trong **Environment Variables** của AWS Lambda. Tuyệt đối không hardcode khóa này vào mã nguồn, cần che/ẩn giá trị Key khi chụp ảnh đưa vào báo cáo hoặc trước khi đẩy tài liệu lên GitHub public.

3. Nhấn **Save**.

### Bước 5.6: Cấu hình S3 Event Trigger (chỉ cho prefix `input/`)
1. Ở sơ đồ **Function overview** của **`<LAMBDA_NAME>`** → nhấn **+ Add trigger**.
2. Chọn **S3** và nhập:
   - **Bucket**: chọn **`<DOCS_BUCKET>`** *(VD: `aws-doc-translator-n4`)*
   - **Event types**: **`All object create events`**
   - **Prefix**: **`input/`** *(BẮT BUỘC nhập đúng `input/` để tránh vòng lặp vô hạn khi Lambda ghi tệp kết quả vào `output/`)*
   - **Suffix**: để trống
   - Tích chọn ô xác nhận **Recursive invocation**.
3. Nhấn **Add**.

### Bước 5.7: Kiểm thử Lambda trực tiếp trên Console
1. Chuyển sang tab **Test** → tạo event tên `test-translate-text`.
2. Dán nội dung file [tests/event-api-text.json](file:///c:/TaiLieu/Cloud/aws-document-translator/tests/event-api-text.json) → nhấn **Test**.
3. Kết quả thành công:
   - `statusCode: 200`
   - `body` có `"success": true` và bản dịch tiếng Việt thật từ Azure AI Translator trong `"translated_text"`.
   - Kiểm tra **DynamoDB → Tables → `<DYNAMODB_TABLE>` → Explore table items** thấy có 1 bản ghi mới.

### Lỗi thường gặp & cách khắc phục (Giai đoạn 5)
- **Lỗi khi Add S3 Trigger: `Configuration is ambiguously defined. Cannot have overlapping suffixes in two rules if the prefixes are overlapping for the same event type`**:
  - Nguyên nhân: Trên bucket **`<DOCS_BUCKET>`** đã tồn tại sẵn 1 Event Notification rule trùng prefix `input/` (từ lần tạo trước hoặc đang trỏ vào hàm Lambda cũ).
  - Khắc phục: Vào **S3 → `<DOCS_BUCKET>` → Properties → Event notifications**:
    - Nếu rule đã trỏ đúng vào **`<LAMBDA_NAME>`** với prefix `input/` → đã có sẵn, không cần tạo lại.
    - Nếu trỏ vào hàm Lambda cũ → tích chọn rule cũ → bấm **Delete** → quay lại tạo trigger cho **`<LAMBDA_NAME>`**.
- **Lỗi khi Add S3 Trigger: `Unable to validate the following destination configurations`**:
  - Nguyên nhân: Lambda chưa kịp cấp/đồng bộ quyền **Resource-based policy** cho `s3.amazonaws.com` (hoặc bucket và Lambda khác Region).
  - Khắc phục chắc chắn 100% (2 bước):
    1. Vào **Lambda → `<LAMBDA_NAME>` → Configuration → Permissions → Resource-based policy statements → Add permissions**:
       - Chọn **AWS service** → Service: **`S3`**
       - **Statement ID**: `allow-s3-trigger`
       - **Source account**: **`<ACCOUNT_ID>`** *(VD: `242197677613`)*
       - **Source ARN**: `arn:aws:s3:::<DOCS_BUCKET>` *(**KHÔNG** có `/*` ở cuối)*
       - **Action**: `lambda:InvokeFunction` → bấm **Save**.
    2. Vào **S3 → `<DOCS_BUCKET>` → Properties → Event notifications → Create event notification**:
       - **Event name**: `trigger-translate-input`, **Prefix**: `input/`
       - **Event types**: dưới mục *Object creation*, tích duy nhất **`All object create events`** *(nếu quên tích sẽ báo `You must choose one or more event types`; để trống tất cả mục bên dưới)*
       - **Destination**: chọn **Lambda function** → chọn **`<LAMBDA_NAME>`** → bấm **Save changes**.
- **Lỗi `Write-Progress : Win32 internal error "Access is denied" 0x5` khi chạy `Compress-Archive`**:
  - Khắc phục: Thêm `$ProgressPreference = 'SilentlyContinue'` trước lệnh hoặc dùng lệnh Python ở Bước 5.1.
- **Nhận `statusCode: 500` với `"message": "Lỗi hệ thống, vui lòng thử lại sau"`**:
  - Kéo xuống mở khung **`Log output`** (hoặc tab **Monitor → View CloudWatch logs → Log stream mới nhất**) để xem lỗi thật:
    - **`HTTP Error 401: Unauthorized`**: Kiểm tra lại `AZURE_TRANSLATOR_KEY` và `AZURE_TRANSLATOR_REGION = eastasia`.
    - **`HTTP Error 404: Not Found` / Endpoint**: Kiểm tra đúng URL của `AZURE_TEXT_ENDPOINT` và `AZURE_DOC_ENDPOINT`.
    - **`ResourceNotFoundException ... PutItem`**: Bảng DynamoDB chưa tạo hoặc sai tên biến `DYNAMODB_TABLE`.
- **Lỗi `Unable to import module 'lambda_function'`**:
  - Do nén sai cấu trúc ZIP (chứa thư mục `backend/` bọc ngoài) → nén lại đúng lệnh ở Bước 5.1.

---

## 7. Giai đoạn 6: Cấu hình và kiểm tra kết nối Azure AI Translator API

### Mục đích
Hiểu cơ chế AWS Lambda gọi sang **Azure AI Translator REST API** (Region `eastasia`) và kiểm thử nhanh Key/Endpoint bằng PowerShell trên máy cá nhân trước khi chạy qua Lambda.

### Cơ chế kết nối từ AWS Lambda tới Azure AI Translator
- Thay vì gọi SDK `boto3.client("translate")` (bị chặn trên AWS Academy Lab), hàm AWS Lambda sử dụng thư viện chuẩn của Python là **`urllib.request`** để gửi HTTPS REST request trực tiếp tới Azure AI Translator mà không cần cài thêm thư viện ngoài.
- Mọi request gửi tới Azure bắt buộc kèm theo **2 HTTP Headers**:
  - `Ocp-Apim-Subscription-Key: <AZURE_TRANSLATOR_KEY>`
  - `Ocp-Apim-Subscription-Region: eastasia`
- **Ưu điểm nổi bật**: Azure AI Translator **tự động hỗ trợ nhận diện ngôn ngữ (`auto`)** cho cả dịch văn bản và dịch tài liệu ngay trong cùng một lời gọi API (chỉ cần bỏ qua tham số `from`), không cần gọi thêm dịch vụ **Amazon Comprehend** (`comprehend:DetectDominantLanguage`) như trên AWS.

### Bước 6.1: Kiểm thử nhanh Text Translation & Tự động nhận diện ngôn ngữ (`auto`) bằng PowerShell
Chạy trực tiếp trên PowerShell ở máy cá nhân để xác minh `AZURE_TRANSLATOR_KEY` còn hoạt động tốt:

```powershell
$headers = @{
    "Ocp-Apim-Subscription-Key"    = "<AZURE_TRANSLATOR_KEY>"
    "Ocp-Apim-Subscription-Region" = "eastasia"
    "Content-Type"                 = "application/json; charset=UTF-8"
}
$body = '[{"Text": "Hello AWS Cloud! This text is translated by Azure AI Translator."}]'

$response = Invoke-RestMethod `
    -Method Post `
    -Uri "https://api.cognitive.microsofttranslator.com/translate?api-version=3.0&to=vi" `
    -Headers $headers `
    -Body $body

$response | ConvertTo-Json -Depth 5
```

- **Kết quả mong đợi**: Trả về JSON chứa `detectedLanguage` (`"language": "en"`, `"score": 1.0`) và mảng `translations` chứa bản dịch tiếng Việt chuẩn xác.

### Bước 6.2: Kiểm tra Document Translation Endpoint bằng PowerShell
Kiểm tra endpoint riêng của tài nguyên `aws-document-translator-api-n4` trên Azure (`AZURE_DOC_ENDPOINT`):

```powershell
$docHeaders = @{
    "Ocp-Apim-Subscription-Key"    = "<AZURE_TRANSLATOR_KEY>"
    "Ocp-Apim-Subscription-Region" = "eastasia"
}

Invoke-RestMethod `
    -Method Get `
    -Uri "https://aws-document-translator-api-n4.cognitiveservices.azure.com/translator/document/formats?api-version=2024-05-01" `
    -Headers $docHeaders | ConvertTo-Json -Depth 4
```

- **Kết quả mong đợi**: Trả về danh sách các định dạng tài liệu được Azure hỗ trợ (`.txt`, `.docx`, ...), xác nhận kết nối và Key hợp lệ.

### Bước 6.3: Kiểm tra chế độ `auto` trong AWS Lambda Console
1. Trong **Lambda → `<LAMBDA_NAME>` → tab Test**, đổi `"source_language": "en"` thành `"source_language": "auto"` rồi nhấn **Test**.
2. Kết quả mong đợi: Trả về `statusCode: 200`, tự động phát hiện ngôn ngữ nguồn và trả về bản dịch chính xác mà không còn gặp lỗi thiếu quyền Amazon Comprehend.

---

## 8. Giai đoạn 7: Tạo API Gateway và kết nối Lambda

### Mục đích
Tạo HTTP API công khai (HTTPS) để trình duyệt gọi vào 5 API của hàm Lambda **`<LAMBDA_NAME>`**.

### Bước 7.1: Tạo HTTP API
1. Đường dẫn Console: **Services → API Gateway → Create API**.
2. Ở mục **HTTP API**, nhấn **Build**.
3. **Bước 1 (Integrations)**:
   - Nhấn **Add integration** → **Lambda** → chọn **`<LAMBDA_NAME>`** *(VD: `aws-document-translator-api-group-4`)* ở `us-east-1`.
   - **API name**: nhập **`<API_NAME>`** *(VD: `aws-document-translator-http-api-group-4`)*.
   - Nhấn **Next**.
4. **Bước 2 (Configure routes)**: Thêm đủ **5 routes** trỏ về **`<LAMBDA_NAME>`** *(giữ nguyên chữ `{id}`, KHÔNG điền Account ID vào trong dấu ngoặc nhọn)*:
   - `POST` — `/translate-text`
   - `POST` — `/documents/upload-url`
   - `GET` — `/requests/{id}/status`
   - `GET` — `/requests/{id}/download-url`
   - `GET` — `/history`
   - Nhấn **Next**.
5. **Bước 3 (Stages)**:
   - **Stage name**: **`$default`** (bật **Auto-deploy = Enabled**).
   - Nhấn **Next** → **Create**.

### Bước 7.2: Lấy `<INVOKE_URL>` và kiểm thử API
1. Ở menu bên trái, vào **Deploy → Stages**:
   - Nếu đã có stage `$default` → sao chép **Invoke URL** (VD: `https://wmcmbs6clh.execute-api.us-east-1.amazonaws.com`, **bỏ dấu `/` ở cuối**).
   - Nếu góc trên bên phải đang hiện `Stage: -` (chưa có stage) → bấm **Create** → đặt tên `$default` → bật **Automatic deployment** → **Create**.
2. Test nhanh bằng PowerShell *(thay `<INVOKE_URL>` bằng URL thật của bạn)*:

```powershell
# Thay <INVOKE_URL> bằng URL thực tế (VD: https://wmcmbs6clh.execute-api.us-east-1.amazonaws.com)
$API_URL = "<INVOKE_URL>"

Invoke-RestMethod -Method Get -Uri "$API_URL/history" -Headers @{ "X-User-Id" = "nhom4-test" }

$body = @{ text = "Hello AWS Cloud"; source_language = "en"; target_language = "vi" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "$API_URL/translate-text" -ContentType "application/json" -Headers @{ "X-User-Id" = "nhom4-test" } -Body $body
```

- **Kết quả mong đợi**: Cả 2 lệnh trả về `success: True`, `message: Success`, lệnh thứ 2 có `status: COMPLETED` và `translated_text`.

### Lỗi thường gặp & cách khắc phục (Giai đoạn 7)
- **Không chắc API Gateway đang gọi hàm Lambda nào (khi có nhiều hàm Lambda)**:
  - Vào **API Gateway → `<API_NAME>` → Develop → Integrations** → bấm vào `POST /translate-text` → xem **Integration target** bên phải; hoặc mở Lambda nhìn sơ đồ **Function overview** xem có khối **API Gateway** nối vào không.
- **Lỗi `Action: apigateway:PUT ... no identity-based policy allows the action`**:
  - Chuyển sang **AWS Academy Learner Lab**.
- **HTTP 404 `{"message": "Not Found"}`**: Kiểm tra lại chính tả 5 routes hoặc kiểm tra đã tạo/deploy stage `$default` chưa.

---

## 9. Giai đoạn 8: Cấu hình và xác minh CORS

### Mục đích
Cho phép trình duyệt gửi request kèm header `Content-Type`, `Authorization`, `X-User-Id` tới API Gateway mà không bị chặn CORS.

### Bước 8.1: Cấu hình CORS trên API Gateway
1. Mở **API Gateway → `<API_NAME>` → Develop → CORS → Configure**.
2. Cấu hình chính xác từng mục *(lưu ý rất quan trọng: phải bấm nút **`Add`** bên cạnh mỗi ô nhập!)*:
   - **Access-Control-Allow-Origin**: gõ `*` → bấm **`Add`** *(phải thấy thẻ `*` hiện ra bên dưới)*.
   - **Access-Control-Allow-Headers**: gõ **`*`** → bấm **`Add`** *(khuyên dùng `*`; nếu nhập từng tên `content-type`, `authorization`, `x-user-id` thì **PHẢI nhập từng cái và bấm `Add` thành 3 thẻ riêng**, tuyệt đối không gõ chung 1 chuỗi có dấu phẩy!)*.
   - **Access-Control-Allow-Methods**: chọn **`GET`**, **`POST`**, **`PUT`**, **`OPTIONS`**.
   - **Access-Control-Max-Age**: `300`.
3. Nhấn **Save**.
4. **Kiểm tra nút `Deploy` ở góc trên bên phải**: nếu nút đen **Deploy** sáng lên (do Auto-deploy đang tắt) → bấm **Deploy → `$default` → Deploy to stage**.

### Bước 8.2: Kiểm tra preflight `OPTIONS` bằng PowerShell
*(Dùng cờ `-UseBasicParsing` để PowerShell 5.1 không hiện cảnh báo bảo mật `[Y] Yes [N] No`)*:

```powershell
# Thay <INVOKE_URL> bằng URL thực tế (VD: https://wmcmbs6clh.execute-api.us-east-1.amazonaws.com)
$res = Invoke-WebRequest -UseBasicParsing -Method Options -Uri "<INVOKE_URL>/translate-text" -Headers @{
  "Origin" = "http://localhost:5500"
  "Access-Control-Request-Method" = "POST"
  "Access-Control-Request-Headers" = "content-type,x-user-id"
}
$res.StatusCode
$res.Headers
```
- **Kết quả mong đợi**: `StatusCode` là **`204`** (hoặc `200`) và trong `Headers` có `Access-Control-Allow-Origin: *`, `Access-Control-Allow-Methods`, `Access-Control-Allow-Headers`.

### Lỗi thường gặp & cách khắc phục (Giai đoạn 8)
- **`OPTIONS` báo `404 {"message":"Not Found"}` hoặc web báo `Không thể kết nối tới máy chủ API. Vui lòng kiểm tra mạng, API_BASE_URL và cấu hình CORS`**:
  - Nguyên nhân 1: Nhập gộp `content-type, authorization, x-user-id` thành **1 thẻ duy nhất** trong `Access-Control-Allow-Headers` → Xóa thẻ đó, đổi thành `*` rồi bấm **Add** → **Save**.
  - Nguyên nhân 2: Gõ `*` vào `Access-Control-Allow-Origin` nhưng quên bấm nút **`Add`** trước khi bấm **Save**.
  - Nguyên nhân 3: Quên bấm nút **Deploy** (góc trên bên phải) khi Auto-deploy đang tắt.
- **PowerShell hỏi `Security Warning: Script Execution Risk ... [Y] Yes [N] No`**:
  - Gõ **`Y`** rồi Enter, hoặc thêm cờ `-UseBasicParsing` như lệnh mẫu ở trên.

---

## 10. Giai đoạn 9: Triển khai Frontend

### Phương án 1 (Khuyên dùng): S3 Static Website Hosting (tạo 1 Bucket riêng khác `<DOCS_BUCKET>`)

> **Tại sao phải tạo 2 S3 Bucket riêng?**
> - `<DOCS_BUCKET>` (VD: `aws-doc-translator-n4`): **Private** — chứa tài liệu mật của người dùng.
> - `<WEB_BUCKET>` (VD: `aws-doc-translator-web-nhom4-pb`): **Public** — chỉ chứa 5 file giao diện tĩnh (`index.html`, `style.css`, `config.js`, `api.js`, `app.js`).

1. **Services → S3 → Create bucket**:
   - **Region**: `us-east-1`
   - **Bucket name**: nhập **`<WEB_BUCKET>`** *(VD: `aws-doc-translator-web-nhom4-pb` — phải duy nhất toàn cầu)*
   - **Block Public Access**:
     - **Bỏ tích cả 5 ô phía trên** (`Block all public access` và 4 ô con).
     - **Chỉ tích duy nhất ô xác nhận màu vàng cuối cùng**: `☑ I acknowledge that the current settings might result in this bucket and the objects within becoming public.`
   - Nhấn **Create bucket**.
2. Mở bucket **`<WEB_BUCKET>`** → tab **Properties** → cuộn xuống **tận cùng bên dưới** mục **Static website hosting → Edit**:
   - Chọn **Enable** → **Host a static website** → **Index document**: `index.html`, **Error document**: `index.html` → **Save changes**.
   - Kéo xuống lại mục **Static website hosting** (cuối tab Properties) để sao chép **Bucket website endpoint** (`<WEB_ENDPOINT>`, VD: `http://aws-doc-translator-web-nhom4-pb.s3-website-us-east-1.amazonaws.com`).
3. Tab **Permissions → Bucket policy → Edit** *(thay `<WEB_BUCKET>` bằng tên bucket web bạn vừa tạo)*:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "PublicReadFrontendNhom4",
      "Effect": "Allow",
      "Principal": "*",
      "Action": "s3:GetObject",
      "Resource": "arn:aws:s3:::<WEB_BUCKET>/*"
    }
  ]
}
```
Nhấn **Save changes**.

### Phương án 2 (Dự phòng nếu Lab chặn Public Bucket Policy)
Chạy frontend cục bộ trên máy cá nhân và kết nối thẳng vào API Gateway AWS thật:
```powershell
python -m http.server 5500 --directory frontend
```
Truy cập `http://localhost:5500`.

---

## 11. Giai đoạn 10: Kết nối Frontend với Backend

### Bước 10.1: Cập nhật `API_BASE_URL`
Mở [frontend/config.js](file:///c:/TaiLieu/Cloud/aws-document-translator/frontend/config.js) và điền **`<INVOKE_URL>`** từ Giai đoạn 7 (không có dấu `/` ở cuối):

```javascript
window.APP_CONFIG = Object.freeze({
  API_BASE_URL: "<INVOKE_URL>", // VD: "https://wmcmbs6clh.execute-api.us-east-1.amazonaws.com"
  // ... giữ nguyên các cấu hình còn lại
});
```

### Bước 10.2: Upload Frontend lên S3 (`<WEB_BUCKET>`)
1. Mở bucket **`<WEB_BUCKET>`** → tab **Objects → Upload**.
2. Bấm **`Add files`** *(**KHÔNG** bấm `Add folder` để tránh tạo thư mục con `frontend/`)* → chọn đủ **5 tệp** bên trong thư mục `frontend/`:
   - `index.html`
   - `style.css`
   - `config.js`
   - `api.js`
   - `app.js`
3. Nhấn **Upload**.

### Bước 10.3: Cập nhật S3 CORS của Bucket tài liệu (`<DOCS_BUCKET>`)
1. Quay lại bucket tài liệu **`<DOCS_BUCKET>`** *(VD: `aws-doc-translator-n4`)* → tab **Permissions** → cuộn xuống cuối trang mục **CORS → Edit**.
2. Cập nhật `AllowedOrigins` có thêm **`<WEB_ENDPOINT>`** *(thay đúng URL web của bạn)* và giữ `"AllowedHeaders": ["*"]`:

```json
[
  {
    "AllowedHeaders": [
      "*"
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
      "http://127.0.0.1:5500",
      "<WEB_ENDPOINT>"
    ],
    "ExposeHeaders": [
      "ETag"
    ],
    "MaxAgeSeconds": 3000
  }
]
```
→ Nhấn **Save changes**.

### Cách kiểm tra kết quả & Lỗi thường gặp (Giai đoạn 9 & 10)
- Mở **`<WEB_ENDPOINT>`** trên trình duyệt, bật **DevTools (F12) → Network & Console**: tải đủ 5 file (HTTP 200), gọi `GET /history` trả HTTP 200, không có lỗi đỏ CORS.
- **Lỗi `404 NoSuchBucket`**: Gõ sai tên `<WEB_BUCKET>` trên thanh địa chỉ trình duyệt (quên hậu tố).
- **Lỗi `404 NoSuchKey — Key: index.html`**: Do upload nhầm bằng **Add folder** tạo ra `frontend/index.html` thay vì `index.html` ở thư mục gốc bucket → xóa thư mục `frontend/` và upload lại bằng **Add files**.
- **Lỗi `Không thể tải tệp lên S3...` (F12 Console hiện `Access to XMLHttpRequest at 'https://<WEB_BUCKET>.s3.amazonaws.com/input/...' blocked by CORS`)**:
  - Nguyên nhân: Điền nhầm biến `S3_BUCKET` trong AWS Lambda thành tên bucket **Web** (`<WEB_BUCKET>`) thay vì bucket **Tài liệu** (`<DOCS_BUCKET>`).
  - Khắc phục: Vào **Lambda → `<LAMBDA_NAME>` → Configuration → Environment variables** đổi `S3_BUCKET` về đúng **`<DOCS_BUCKET>`** → **Save**.

---

## 12. Giai đoạn 11: Kiểm thử toàn bộ ứng dụng

| STT | Chức năng | Thao tác kiểm thử | Kết quả mong đợi |
| --- | --- | --- | --- |
| 1 | **Dịch văn bản (15 ngôn ngữ)** | Tab *Dịch văn bản*: chọn cặp ngôn ngữ bất kỳ trong 15 ngôn ngữ (VD: `Tiếng Anh → Tiếng Việt`, `Tiếng Thái → Tiếng Việt`), nhập văn bản, bấm **Dịch văn bản** | Hiện loading, hiển thị bản dịch thật từ Azure AI Translator, bật nút **Sao chép**, thống kê *Từ đã dịch* tăng |
| 2 | **Dịch văn bản (`auto`)** | Chọn nguồn `Tự động nhận diện`, nhập tiếng Anh/Pháp/Nhật, bấm **Dịch văn bản** | Hoạt động 100% nhờ Azure AI Translator tự động nhận diện ngôn ngữ, trả về bản dịch chính xác mà không còn lo lỗi thiếu quyền Amazon Comprehend của Lab |
| 3 | **Upload & Dịch tài liệu (có hỗ trợ `auto`)** | Tab *Dịch tài liệu*: chọn `Tự động nhận diện` hoặc ngôn ngữ cụ thể → đích `Tiếng Anh`/`Tiếng Việt`, chọn tệp `.txt` hoặc `.docx` nhỏ (< 1 MB), bấm **Tải lên và dịch** | Thanh tiến trình upload S3 chạy đến 100%; S3 Trigger trên `input/` kích hoạt Lambda → Lambda đọc file, gọi Azure AI Translator dịch, lưu file kết quả vào `output/` và cập nhật trạng thái trong DynamoDB thành `COMPLETED` *(xử lý nhanh trong khoảng 3–15 giây với tệp nhỏ)* |
| 4 | **Tải tài liệu đã dịch** | Khi trạng thái `Hoàn tất`, bấm **Tải bản dịch** | Tải về tệp thật (`<lang>.<tên-tệp>`) chứa nội dung đã dịch giữ nguyên bố cục đoạn văn |
| 5 | **Lịch sử dịch (DynamoDB)** | Chuyển sang tab *Lịch sử dịch*, bấm **F5** tải lại trang | Lịch sử vẫn giữ nguyên từ DynamoDB; nút **Tải xuống** hoạt động cho cả Văn bản lẫn Tài liệu |
| 6 | **Xử lý lỗi & dữ liệu sai** | Thử gửi văn bản rỗng, chọn nguồn = đích, chọn tệp `.pdf` hoặc tệp > 10 MB | Hiển thị thông báo lỗi tiếng Việt rõ ràng, không gửi request thừa, giao diện không bị treo |

> **Lưu ý khi bấm `Tải bản dịch` trên Chrome (S3 Static Website chạy `http://`):**
> Chrome có thể hiện cảnh báo *"The file at 'blob:http://...' was loaded over an insecure connection"* / *"Insecure download blocked"* ở mục **Downloads** (góc trên bên phải) vì S3 Static Website Hosting mặc định dùng `http://`. Đây **không phải lỗi ứng dụng** — chỉ cần bấm **`Keep` (Giữ lại)** để tải file bình thường. *(Trên môi trường production thực tế, gắn thêm Amazon CloudFront để phục vụ qua `https://` sẽ không còn cảnh báo này).*

---

## 13. Kiểm tra CloudWatch Logs, Dọn dẹp tài nguyên & Chuẩn bị báo cáo

### 13.1. Kiểm tra CloudWatch Logs
- Đường dẫn: **Services → CloudWatch → Logs → Log groups → `/aws/lambda/<LAMBDA_NAME>`**.
- Mở **Log stream** mới nhất để xem log từng request, sự kiện S3 trigger và traceback lỗi nếu có.

### 13.2. Dọn dẹp tài nguyên sau khi báo cáo (nếu cần)
1. **Empty** rồi **Delete** 2 S3 Bucket: `<DOCS_BUCKET>` và `<WEB_BUCKET>`.
2. Xóa API `<API_NAME>` trong **API Gateway**.
3. Xóa hàm `<LAMBDA_NAME>` trong **Lambda** *(và xóa hàm Lambda cũ nếu còn dư; không xóa `ModLabRole`, `MainMonitoringFunction`)*.
4. Xóa bảng `<DYNAMODB_TABLE>` trong **DynamoDB**.
5. Xóa Log Group `/aws/lambda/<LAMBDA_NAME>` trong **CloudWatch**.
*(Không xóa `LabRole` mặc định của AWS Academy).*

### 13.3. Gợi ý nội dung báo cáo & thuyết trình đồ án (Nhóm 4)
- **Kiến trúc Multi-Cloud / Hybrid Serverless (AWS + Azure AI)**: Nhấn mạnh cách Nhóm 4 xử lý linh hoạt giới hạn IAM/SCP của môi trường AWS Academy Lab bằng cách kết hợp hạ tầng Serverless mạnh mẽ của AWS (S3, Lambda, API Gateway, DynamoDB, CloudWatch) với dịch vụ AI của Microsoft Azure (**Azure AI Translator**, Region `eastasia`), vừa vượt qua hoàn toàn rào cản phân quyền vừa hỗ trợ **15 ngôn ngữ** và nhận diện ngôn ngữ tự động (`auto`) cho cả văn bản lẫn tài liệu `.txt`/`.docx`.
- **Kiến trúc Serverless**: Trình bày sơ đồ ở Mục 1.1; giải thích cơ chế **Presigned URL** (tránh giới hạn payload của API Gateway/Lambda) và **S3 Event Trigger** chỉ trên `input/` (tránh vòng lặp vô hạn với `output/`).
- **Thiết kế DynamoDB**: Khóa chính `(user_id, request_id)` cho phép `Query` lịch sử theo người dùng hiệu quả mà không cần `Scan`.
- **An toàn & Thực tế triển khai**: Không hardcode AWS credentials hay `AZURE_TRANSLATOR_KEY` (chỉ lưu trong Lambda Environment Variables), tách riêng bucket web (public) và bucket tài liệu (private), cấu hình CORS chặt chẽ, và nêu rõ các giới hạn IAM/SCP thực tế trên môi trường AWS Academy Lab ở Mục 14.

---

## 14. Phụ lục: Bảng tổng hợp các lỗi phân quyền thực tế trên AWS Academy Lab

Khi triển khai thử nghiệm trên bài Lab **Cloud Web Application Builder** (Account ID: `174741165015`, Region: `us-east-1`), Nhóm 4 đã ghi nhận thực tế **5 lỗi phân quyền** sau (làm minh chứng thực tế cho báo cáo đồ án và lý do thiết kế kiến trúc Hybrid AWS + Azure AI):

| STT | Giai đoạn | Dịch vụ | Principal | Lỗi thực tế ghi nhận | Kết luận & Giải pháp khắc phục |
| --- | --- | --- | --- | --- | --- |
| 1 | Giai đoạn 3 | **DynamoDB** | `voclabs` | `dynamodb:CreateTable` — `AccessDenied` (`no identity-based policy allows...`) | Tài khoản Lab không được cấp quyền tạo bảng DynamoDB → Chuyển sang **AWS Academy Learner Lab** |
| 2 | Giai đoạn 4 | **IAM** | `voclabs` | `iam:AttachRolePolicy` trên `role/LabRole` — **Explicit deny** (từ SCP `Root` và Identity-based policy) | AWS Academy khóa cứng không cho tự gắn thêm policy vào `LabRole` → **Giải pháp triệt để của Nhóm 4**: Tích hợp **Azure AI Translator API (`eastasia`)** thay cho Amazon Translate nên không cần gắn thêm quyền `TranslateFullAccess` vào `LabRole` |
| 3 | Giai đoạn 5 | **Amazon Translate** | `LabRole` | `translate:TranslateText` — `AccessDeniedException` | `LabRole` của bản Lab bị chặn quyền gọi Amazon Translate → **Giải pháp triệt để của Nhóm 4**: Thay thế hoàn toàn bằng **Azure AI Translator API (`eastasia`)** gọi qua HTTPS từ AWS Lambda |
| 4 | Giai đoạn 5 | **DynamoDB** | `LabRole` | `PutItem` — `ResourceNotFoundException` | Hệ quả của lỗi #1 do bảng `TranslationHistory` chưa được tạo |
| 5 | Giai đoạn 7 | **API Gateway** | `voclabs` | `apigateway:PUT` trên `/apis` — `AccessDenied` | Tài khoản Lab không được cấp quyền tạo HTTP API → Chuyển sang **AWS Academy Learner Lab** |

- **Kết quả triển khai hoàn chỉnh trên AWS Academy Learner Lab (Account ID `242197677613`)**: Toàn bộ 5 API, dịch văn bản & tài liệu `.txt`/`.docx` (15 ngôn ngữ + `auto`), S3 Presigned URL + S3 Event Trigger (`input/` → `output/`), DynamoDB `TranslationHistory` và Frontend S3 Static Website Hosting đều hoạt động ổn định end-to-end.
