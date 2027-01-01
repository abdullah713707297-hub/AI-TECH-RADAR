# AI & TECH RADAR
**YOUR WINDOW TO THE FUTURE** — منصة عربية لأخبار الذكاء الاصطناعي والتكنولوجيا واكتشاف أدوات GitHub.
صاحب المشروع: **عبدالله مصلح**.

## الحالة: v3.0 — عربي أولاً: أخبار عربية + ملخص اليوم + الأكثر رواجاً + قاموس عربي + شرح عربي للمشاريع
- ✅ بنية مشروع مستقلة تماماً (لا اعتماد على موقع سابق).
- ✅ معاينة حية تعمل من المتصفح: `preview/index.html` — أخبار Hacker News، مشاريع GitHub، نماذج وأدوات Hugging Face، أمن سيبراني، بحث وتصنيفات. بيانات حية من مصادرها، وحالة فشل صريحة بدل بيانات قديمة.
- ✅ خلفية FastAPI: `backend/app/main.py` — `/healthz`، `/api/github`، `/api/news`، `/api/models` مع تخزين مؤقت ومنع تكرار وتصنيف تلقائي.
- ✅ مخطط PostgreSQL كامل: `database/schema.sql` (users/roles/news/repos/tools/models/bookmarks/follows/notifications/sync/audit…).
- ✅ واجهة Next.js + TypeScript + Tailwind (هيكل): `frontend/`.
- ✅ اختبارات وحدة للمنطق الأساسي: `backend/tests/`.
- ✅ المنصة كاملة في `index.html`: أخبار، شركات، GitHub RADAR، أدوات ومقارنة، نماذج ومقارنة، تكنولوجيا، أمن سيبراني، مختبر، مفضلة، ملخص يوم، إشعارات، إدارة ومزامنة — بيانات حية من GitHub/Hugging Face/Hacker News.
- ✅ خلفية FastAPI تخدم المنصة وواجهاتها + تسجيل/دخول (كلمات مرور مشفرة PBKDF2) + إحصائيات إدارة محمية بـ`ADMIN_TOKEN` + مخطط PostgreSQL في `database/schema.sql`.
- ✅ نشر Render جاهز: `render.yaml` (خدمة مجانية، فحص صحة /healthz). الخطوة الأخيرة: إنشاء مستودع GitHub `AI-TECH-RADAR` ورفع المشروع ثم ربطه بـRender Blueprint.

## التشغيل المحلي
- المعاينة: افتح `preview/index.html` في المتصفح.
- الخلفية: `cd backend && pip install -r requirements.txt && uvicorn app.main:app --reload`
- الاختبارات: `python3 -m unittest discover -s backend/tests -v` (من جذر المشروع، مع `PYTHONPATH=backend` عند الحاجة)

## المراحل القادمة
3) أقسام الأخبار/الأدوات/المشاريع كاملة 4) ربط RSS والمدونات الرسمية 5) محرك مزامنة دوري
6) ترجمة/تلخيص بالذكاء الاصطناعي (يحتاج مفتاحاً بموافقة) 7) مستخدمون ولوحة تحكم بصلاحيات خادم
8) بحث موحد وإشعارات ومفضلة 9) اختبارات شاملة 10) نشر Render بموافقة صريحة.

## المصداقية
لا أخبار وهمية، لا نجوم مخترعة، رابط المصدر الأصلي دائماً، وتاريخ آخر مزامنة ظاهر.
