# Supabase recovery OTP setup

The Website recovery dialog accepts exactly six digits and uses Supabase Auth (`resetPasswordForEmail`, `verifyOtp` with `type: "recovery"`, then `updateUser`). No password or recovery code is stored by LrnMath.

Before enabling this flow in Supabase:

1. Open **Authentication → Providers → Email** in the Supabase Dashboard.
2. Set **OTP Length** to **6**. This is a project-wide Auth setting; the HTML field count does not change the code Supabase sends.
3. Open **Authentication → Email Templates → Reset Password** and make the template deliver the token with `{{ .Token }}`. The email must show a six-digit code and explain that it is entered at the LrnMath login page. A template that only sends `{{ .ConfirmationURL }}` will not work with this OTP dialog.
4. Keep the configured SMTP provider and rate limits enabled. The browser shows the same success message whether the email exists or not.
5. Add the deployed Website origin to **Authentication → URL Configuration → Redirect URLs**. The current redirect is `/login#forgot-password`; OTP verification itself is performed through the Supabase Auth API.
6. Apply the same six-digit OTP choice/template consistency to the existing signup confirmation flow, which also renders six fields.

Do not copy a service/secret key into the Website. These Dashboard changes are manual and have not been applied by this repository change.
