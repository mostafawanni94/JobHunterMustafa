# دليل الإعداد (للمرحلة 1)

هذه الخطوات تحتاج حوالي 20 دقيقة، ومرة واحدة فقط. **لا تكتب أي مفتاح في المحادثة مع Claude.** كل مفتاح يوضع مباشرة في GitHub Secrets (الخطوة 4).

## 1. مفتاح Claude API (مدفوع، حوالي 5 دولارات كحد أدنى)

1. افتح https://platform.claude.com وسجّل الدخول.
2. من Billing اشحن رصيداً (أقل مبلغ 5 دولارات). الاستهلاك المتوقع أقل من 5 دولارات شهرياً.
3. يُنصح بوضع حد شهري للصرف (Spend limit) مثل 10 دولارات.
4. من API Keys اضغط Create Key، وسمّه `jobhunter`، ثم انسخ المفتاح. يبدأ بـ `sk-ant-`.

## 2. حساب Adzuna (مجاني)

1. افتح https://developer.adzuna.com واضغط Register.
2. بعد التسجيل ستجد `app_id` و`app_key` في صفحة حسابك. انسخهما.

## 3. Supabase (مجاني)

1. افتح https://supabase.com وسجّل الدخول بحساب GitHub.
2. اضغط New project، وسمّه `jobhunter`، واختر منطقة في أوروبا (EU). احفظ كلمة سر قاعدة البيانات في مكان آمن.
3. افتح SQL Editor في Supabase، والصق محتوى الملف [`db/schema.sql`](../db/schema.sql) كاملاً، ثم اضغط Run. هذا ينشئ الجداول.
4. بعد ذلك افتح Project Settings ثم API، وانسخ:
   - `Project URL`
   - مفتاح الخادم السري (secret / `service_role`). **هذا المفتاح سري ولا يُشارك.**

## 4. إضافة المفاتيح إلى GitHub Secrets

في repository `JobHunterMustafa` على GitHub افتح Settings، ثم Secrets and variables، ثم Actions، ثم اضغط New repository secret. أضف كل مفتاح بالاسم التالي بالضبط:

| الاسم | القيمة |
| --- | --- |
| `ANTHROPIC_API_KEY` | مفتاح Claude |
| `ADZUNA_APP_ID` | app_id من Adzuna |
| `ADZUNA_APP_KEY` | app_key من Adzuna |
| `SUPABASE_URL` | Project URL |
| `SUPABASE_SERVICE_KEY` | المفتاح السري من Supabase |

عندما تنتهي، أخبر Claude في المحادثة بكلمة "المفاتيح جاهزة" فقط، بدون كتابة أي مفتاح.

## 5. أول تشغيل (للتجربة)

1. في الـ repository افتح تبويب **Actions**. إذا ظهر زر لتفعيل الـ workflows فاضغطه.
2. اختر **verify-company-boards** ثم Run workflow. هذا يفحص قائمة الشركات المرشحة ويحدد أيها له صفحة توظيف حقيقية.
3. اختر **hourly-job-search** ثم Run workflow. هذا أول جلب حقيقي للوظائف.
4. بعدها يعمل البحث تلقائياً كل ساعة من 7 صباحاً إلى 11 ليلاً.

## لاحقاً (المرحلة 2)

- بوت Telegram عبر @BotFather للتنبيهات.
- ربط Gmail بصلاحية قراءة فقط لتنبيهات الوظائف.
- تفعيل Job Alerts على LinkedIn وIndeed وNationale Vacaturebank وGlassdoor وWerk.nl. سيعطيك Claude نص البحث المناسب لكل موقع.

## ملاحظة الخصوصية

الـ repository عام (Public)، لذلك لا يحتوي أي بيانات شخصية. ملفك الشخصي يوضع كـ Secret باسم `PROFILE_YAML`، وسيعطيك Claude محتواه جاهزاً في ملف داخل مجلد المشروع لتنسخه. الـ Secrets في GitHub لا تظهر للعامة حتى في repository عام.

## المرحلة 2: تحليل الوظائف ونسبة التوافق

1. في Supabase > SQL Editor: انسخ محتوى `db/migrations/002_extraction.sql` كاملاً واضغط Run (مرة واحدة فقط).
2. في GitHub > Settings > Secrets and variables > Actions تأكد أن هذين موجودان:
   - `ANTHROPIC_API_KEY`: مفتاح Claude من console.anthropic.com
   - `PROFILE_YAML`: محتوى ملفك الشخصي (لا يُطبع أبداً في السجلات)
3. من تبويب Actions شغّل `hourly-job-search` بزر Run workflow.
4. لرؤية النتائج: Supabase > Table Editor > `top_matches` (الأعلى توافقاً أولاً، مع الشرح والرابط).

التكلفة: كل إعلان يُقرأ مرة واحدة فقط بـ Claude Haiku 5.5 (تقريباً أقل من سنت لكل 10 إعلانات)، وبحد أقصى 150 إعلاناً في كل تشغيل.

## تنبيهات LinkedIn وIndeed عبر Gmail

النظام لا يفتح LinkedIn أو Indeed. يقرأ فقط رسائل التنبيهات التي يرسلونها إلى Gmail، والقراءة فقط (لا يحذف ولا يعلّم كمقروء ولا يرسل).

1. فعّل التحقق بخطوتين في حساب Google إن لم يكن مفعلاً.
2. افتح https://myaccount.google.com/apppasswords واعمل App password باسم JobHunter.
3. أضف في GitHub Secrets:
   - `GMAIL_ADDRESS`: عنوان Gmail
   - `GMAIL_APP_PASSWORD`: الرمز من 16 حرفاً
4. في LinkedIn وIndeed اعمل Job alerts للوظائف التي تريدها، واختر الإرسال بالإيميل يومياً.

## المرحلة 3: تجهيز الطلبات

1. في Supabase > SQL Editor شغّل `db/migrations/003_applications.sql` مرة واحدة.
2. كل تشغيل يجهز حتى 5 مسودات (CV مخصص + رسالة) للوظائف التي نتيجتها 75 أو أكثر وإعلانها كامل.
3. المسودات تظهر في Supabase > Table Editor > `drafts`. لا يُرسل أي شيء بدون موافقتك.
