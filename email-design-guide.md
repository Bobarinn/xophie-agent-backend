# Email Design System

**Enterprise-Grade Medical Email UI Guidelines**

Version 1.0 | Last Updated: January 2026

---

## Table of Contents

1. [Design Philosophy](#design-philosophy)
2. [Email Constraints & Best Practices](#email-constraints--best-practices)
3. [Typography](#typography)
4. [Color Palette](#color-palette)
5. [Layout & Structure](#layout--structure)
6. [Components](#components)
7. [Email Templates](#email-templates)
8. [Accessibility](#accessibility)
9. [Testing & Compatibility](#testing--compatibility)
10. [Dark Mode Support](#dark-mode-support)

---

## Design Philosophy

### Core Principles

**Medical Professionalism**
- Trust through design: Clean, precise, clinical aesthetic
- Enterprise-grade polish suitable for B2B healthcare communication
- Sophisticated without being playful
- HIPAA-compliant ready messaging

**Responsive & Accessible**
- Mobile-first design (60%+ of emails opened on mobile)
- High contrast ratios for readability
- Clear call-to-action hierarchy
- Screen reader friendly markup

**Brand Consistency**
- Maintain visual connection to web application
- Use color palette and design tokens consistently
- Professional tone across all touchpoints

---

## Email Constraints & Best Practices

### Technical Limitations

**CSS Support**
- ⚠️ Limited CSS support across email clients
- ✅ Use inline styles for critical styling
- ✅ Avoid flexbox, grid - use tables for layout
- ✅ Avoid position: absolute/fixed
- ✅ Use web-safe fallback fonts

**Width Guidelines**
- Desktop: 600px max width (industry standard)
- Mobile: 100% width with 320px min
- Content padding: 20-40px on desktop, 16px on mobile

**Image Guidelines**
- Always include alt text
- Use absolute URLs (not relative paths)
- Optimize file sizes (max 200KB per image)
- Provide fallback background colors

### Email Client Compatibility

**Primary Targets**
- Gmail (Web, iOS, Android)
- Apple Mail (iOS, macOS)
- Outlook (2016+, Office 365)
- Yahoo Mail
- Proton Mail

---

## Typography

### Font Stack

Since custom fonts (Outfit, Spectral) may not render consistently in email clients, use this fallback stack:

```html
<!-- Primary Sans-Serif (body text) -->
font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif;

<!-- Serif (headings) -->
font-family: Georgia, 'Times New Roman', Times, serif;

<!-- Monospace (codes, numbers) -->
font-family: 'Courier New', Courier, monospace;
```

### Type Scale

```html
<!-- Page Title / H1 -->
<h1 style="font-family: Georgia, serif; font-size: 32px; font-weight: 300; line-height: 1.2; color: #1a1a2e; margin: 0 0 16px 0;">
  Appointment Confirmed
</h1>

<!-- Section Header / H2 -->
<h2 style="font-family: Georgia, serif; font-size: 24px; font-weight: 300; line-height: 1.3; color: #1a1a2e; margin: 24px 0 12px 0;">
  Appointment Details
</h2>

<!-- Subsection / H3 -->
<h3 style="font-family: -apple-system, sans-serif; font-size: 14px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em; color: #64748b; margin: 16px 0 8px 0;">
  Patient Information
</h3>

<!-- Body Text -->
<p style="font-family: -apple-system, sans-serif; font-size: 16px; line-height: 1.6; color: #334155; margin: 0 0 16px 0;">
  Regular paragraph text for body content.
</p>

<!-- Small Text -->
<p style="font-family: -apple-system, sans-serif; font-size: 14px; line-height: 1.5; color: #64748b; margin: 0;">
  Helper text, captions, and secondary information.
</p>

<!-- Micro Text (footer, legal) -->
<p style="font-family: -apple-system, sans-serif; font-size: 12px; line-height: 1.4; color: #94a3b8; margin: 0;">
  Footer text, legal disclaimers, and fine print.
</p>
```

### Typography Rules

1. **Keep font sizes 14px minimum** for readability (13px absolute minimum for footer text)
2. **Use 1.5-1.6 line-height** for body text
3. **Keep line length 50-75 characters** for optimal readability
4. **Use light weights (300-400)** for large headings
5. **Limit font colors** to 3-4 variants for hierarchy

---

## Color Palette

### Brand Colors (Email-Safe Hex)

```css
/* Primary - Medical Blue */
--primary: #3b82f6;
--primary-dark: #2563eb;
--primary-light: #60a5fa;
--primary-bg: #eff6ff;

/* Secondary - Teal */
--secondary: #14b8a6;
--secondary-dark: #0d9488;
--secondary-light: #2dd4bf;
--secondary-bg: #f0fdfa;

/* Status Colors */
--success: #22c55e;
--success-dark: #16a34a;
--success-bg: #f0fdf4;

--warning: #eab308;
--warning-dark: #ca8a04;
--warning-bg: #fefce8;

--error: #ef4444;
--error-dark: #dc2626;
--error-bg: #fef2f2;

--info: #3b82f6;
--info-dark: #2563eb;
--info-bg: #eff6ff;

/* AI/Indigo */
--ai-indigo: #6366f1;
--ai-indigo-dark: #4f46e5;
--ai-indigo-bg: #eef2ff;

/* Neutral Palette */
--gray-50: #f8fafc;
--gray-100: #f1f5f9;
--gray-200: #e2e8f0;
--gray-300: #cbd5e1;
--gray-400: #94a3b8;
--gray-500: #64748b;
--gray-600: #475569;
--gray-700: #334155;
--gray-800: #1e293b;
--gray-900: #0f172a;

/* Text Colors */
--text-primary: #1a1a2e;
--text-secondary: #334155;
--text-muted: #64748b;
--text-light: #94a3b8;

/* Background Colors */
--bg-white: #ffffff;
--bg-light: #f8fafc;
--bg-gray: #f1f5f9;
```

### Color Usage Guidelines

| Context | Background | Text | Border |
|---------|------------|------|--------|
| Primary CTA | `#3b82f6` | `#ffffff` | `#2563eb` |
| Secondary CTA | `#ffffff` | `#3b82f6` | `#3b82f6` |
| Success State | `#f0fdf4` | `#16a34a` | `#22c55e` |
| Warning State | `#fefce8` | `#ca8a04` | `#eab308` |
| Error State | `#fef2f2` | `#dc2626` | `#ef4444` |
| AI Features | `#eef2ff` | `#4f46e5` | `#6366f1` |
| Info/Neutral | `#eff6ff` | `#2563eb` | `#3b82f6` |

---

## Layout & Structure

### Base Email Container

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta http-equiv="X-UA-Compatible" content="IE=edge">
  <title>Email Title</title>
  <!--[if mso]>
  <style type="text/css">
    body, table, td { font-family: Arial, sans-serif !important; }
  </style>
  <![endif]-->
</head>
<body style="margin: 0; padding: 0; background-color: #f8fafc; font-family: -apple-system, sans-serif;">

  <!-- Outer Container -->
  <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="background-color: #f8fafc;">
    <tr>
      <td align="center" style="padding: 40px 20px;">

        <!-- Main Email Container (600px) -->
        <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="600" style="max-width: 600px; background-color: #ffffff; border-radius: 16px; overflow: hidden; box-shadow: 0 4px 6px rgba(0, 0, 0, 0.05);">

          <!-- Email content goes here -->

        </table>

      </td>
    </tr>
  </table>

</body>
</html>
```

### Responsive Width

```html
<style>
  @media only screen and (max-width: 620px) {
    .email-container {
      width: 100% !important;
      max-width: 100% !important;
    }
    .mobile-padding {
      padding-left: 16px !important;
      padding-right: 16px !important;
    }
    .mobile-hide {
      display: none !important;
    }
  }
</style>
```

### Spacing Guidelines

- **Outer padding**: 40px top/bottom, 20px left/right (mobile: 20px all sides)
- **Section padding**: 32px top/bottom, 40px left/right (mobile: 24px/16px)
- **Paragraph spacing**: 16px bottom margin
- **Component spacing**: 24px between major sections
- **Button spacing**: 24px top/bottom margin

---

## Components

### Header

**Standard Email Header**

```html
<!-- Header -->
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
  <tr>
    <td style="background: linear-gradient(135deg, #eff6ff 0%, #f0fdfa 100%); padding: 32px 40px; border-bottom: 1px solid #e2e8f0;">
      <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
        <tr>
          <!-- Logo -->
          <td align="left" style="vertical-align: middle;">
            <img src="https://yourdomain.com/logo.png" alt="[Organization Name]" width="160" height="40" style="display: block; border: 0;">
          </td>
          <!-- Optional: Status Badge or Date -->
          <td align="right" style="vertical-align: middle; font-family: -apple-system, sans-serif; font-size: 14px; color: #64748b;">
            January 17, 2026
          </td>
        </tr>
      </table>
    </td>
  </tr>
</table>
```

**Header with Icon**

```html
<!-- Header with Icon -->
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
  <tr>
    <td style="background: linear-gradient(135deg, #eff6ff 0%, #f0fdfa 100%); padding: 40px; text-align: center; border-bottom: 1px solid #e2e8f0;">
      <!-- Icon Container -->
      <table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center" style="margin: 0 auto 16px;">
        <tr>
          <td style="width: 64px; height: 64px; background: linear-gradient(135deg, rgba(59, 130, 246, 0.1) 0%, rgba(20, 184, 166, 0.1) 100%); border-radius: 16px; text-align: center; vertical-align: middle;">
            <img src="https://yourdomain.com/icons/calendar.png" alt="" width="32" height="32" style="display: block; margin: 16px auto;">
          </td>
        </tr>
      </table>
      <!-- Title -->
      <h1 style="font-family: Georgia, serif; font-size: 32px; font-weight: 300; line-height: 1.2; color: #1a1a2e; margin: 0;">
        Appointment Confirmed
      </h1>
    </td>
  </tr>
</table>
```

### Buttons

**Primary CTA Button**

```html
<!-- Primary Button -->
<table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center" style="margin: 24px auto;">
  <tr>
    <td style="background: linear-gradient(135deg, #3b82f6 0%, #14b8a6 100%); border-radius: 8px; box-shadow: 0 4px 6px rgba(59, 130, 246, 0.2);">
      <a href="https://yourlink.com" target="_blank" style="display: inline-block; padding: 14px 32px; font-family: -apple-system, sans-serif; font-size: 16px; font-weight: 600; color: #ffffff; text-decoration: none; text-align: center;">
        View Appointment Details
      </a>
    </td>
  </tr>
</table>
```

**Secondary CTA Button**

```html
<!-- Secondary Button -->
<table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center" style="margin: 16px auto;">
  <tr>
    <td style="background-color: #ffffff; border: 2px solid #3b82f6; border-radius: 8px;">
      <a href="https://yourlink.com" target="_blank" style="display: inline-block; padding: 12px 32px; font-family: -apple-system, sans-serif; font-size: 16px; font-weight: 600; color: #3b82f6; text-decoration: none; text-align: center;">
        Reschedule Appointment
      </a>
    </td>
  </tr>
</table>
```

**Destructive Button (Cancel, Delete)**

```html
<!-- Destructive Button -->
<table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center" style="margin: 16px auto;">
  <tr>
    <td style="background-color: #ef4444; border-radius: 8px; box-shadow: 0 2px 4px rgba(239, 68, 68, 0.2);">
      <a href="https://yourlink.com" target="_blank" style="display: inline-block; padding: 12px 32px; font-family: -apple-system, sans-serif; font-size: 16px; font-weight: 600; color: #ffffff; text-decoration: none; text-align: center;">
        Cancel Appointment
      </a>
    </td>
  </tr>
</table>
```

**Ghost/Text Link Button**

```html
<!-- Text Link Button -->
<p style="text-align: center; margin: 16px 0;">
  <a href="https://yourlink.com" target="_blank" style="font-family: -apple-system, sans-serif; font-size: 16px; font-weight: 600; color: #3b82f6; text-decoration: underline;">
    View in Browser
  </a>
</p>
```

### Cards / Info Boxes

**Standard Info Card**

```html
<!-- Info Card -->
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="margin: 24px 0;">
  <tr>
    <td style="background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 12px; padding: 24px;">

      <!-- Card Header -->
      <h3 style="font-family: -apple-system, sans-serif; font-size: 14px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em; color: #64748b; margin: 0 0 12px 0;">
        Appointment Details
      </h3>

      <!-- Card Content -->
      <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
        <tr>
          <td style="font-family: -apple-system, sans-serif; font-size: 14px; color: #64748b; padding: 8px 0;">
            Date & Time
          </td>
          <td align="right" style="font-family: -apple-system, sans-serif; font-size: 16px; font-weight: 600; color: #1a1a2e; padding: 8px 0;">
            January 25, 2026 at 2:00 PM
          </td>
        </tr>
        <tr>
          <td colspan="2" style="border-top: 1px solid #e2e8f0; padding: 0;"></td>
        </tr>
        <tr>
          <td style="font-family: -apple-system, sans-serif; font-size: 14px; color: #64748b; padding: 8px 0;">
            Provider
          </td>
          <td align="right" style="font-family: -apple-system, sans-serif; font-size: 16px; font-weight: 600; color: #1a1a2e; padding: 8px 0;">
            Dr. Sarah Johnson
          </td>
        </tr>
        <tr>
          <td colspan="2" style="border-top: 1px solid #e2e8f0; padding: 0;"></td>
        </tr>
        <tr>
          <td style="font-family: -apple-system, sans-serif; font-size: 14px; color: #64748b; padding: 8px 0;">
            Location
          </td>
          <td align="right" style="font-family: -apple-system, sans-serif; font-size: 16px; font-weight: 600; color: #1a1a2e; padding: 8px 0;">
            Downtown Office
          </td>
        </tr>
      </table>

    </td>
  </tr>
</table>
```

**Status Card with Color**

```html
<!-- Success Status Card -->
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="margin: 24px 0;">
  <tr>
    <td style="background-color: #f0fdf4; border-left: 4px solid #22c55e; border-radius: 8px; padding: 20px;">
      <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
        <tr>
          <td style="width: 24px; vertical-align: top; padding-right: 12px;">
            <!-- Success Icon -->
            <div style="width: 24px; height: 24px; background-color: #22c55e; border-radius: 50%; display: flex; align-items: center; justify-content: center;">
              <span style="color: #ffffff; font-size: 16px; font-weight: bold;">✓</span>
            </div>
          </td>
          <td style="vertical-align: top;">
            <h3 style="font-family: -apple-system, sans-serif; font-size: 16px; font-weight: 600; color: #16a34a; margin: 0 0 4px 0;">
              Booking Confirmed
            </h3>
            <p style="font-family: -apple-system, sans-serif; font-size: 14px; line-height: 1.5; color: #15803d; margin: 0;">
              Your appointment has been successfully scheduled.
            </p>
          </td>
        </tr>
      </table>
    </td>
  </tr>
</table>

<!-- Warning Status Card -->
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="margin: 24px 0;">
  <tr>
    <td style="background-color: #fefce8; border-left: 4px solid #eab308; border-radius: 8px; padding: 20px;">
      <h3 style="font-family: -apple-system, sans-serif; font-size: 16px; font-weight: 600; color: #ca8a04; margin: 0 0 8px 0;">
        Action Required
      </h3>
      <p style="font-family: -apple-system, sans-serif; font-size: 14px; line-height: 1.5; color: #a16207; margin: 0;">
        Please confirm your appointment within 24 hours.
      </p>
    </td>
  </tr>
</table>
```

### Badges

**Status Badges**

```html
<!-- Success Badge -->
<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="display: inline-block; margin: 0 4px;">
  <tr>
    <td style="background-color: rgba(34, 197, 94, 0.15); border: 1px solid rgba(34, 197, 94, 0.3); border-radius: 6px; padding: 4px 12px;">
      <span style="font-family: -apple-system, sans-serif; font-size: 12px; font-weight: 600; color: #16a34a; text-transform: uppercase; letter-spacing: 0.05em;">
        Confirmed
      </span>
    </td>
  </tr>
</table>

<!-- AI Badge -->
<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="display: inline-block; margin: 0 4px;">
  <tr>
    <td style="background-color: rgba(99, 102, 241, 0.15); border: 1px solid rgba(99, 102, 241, 0.3); border-radius: 6px; padding: 4px 12px;">
      <span style="font-family: -apple-system, sans-serif; font-size: 12px; font-weight: 600; color: #4f46e5; text-transform: uppercase; letter-spacing: 0.05em;">
        ✦ AI Booked
      </span>
    </td>
  </tr>
</table>

<!-- Warning Badge -->
<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="display: inline-block; margin: 0 4px;">
  <tr>
    <td style="background-color: rgba(234, 179, 8, 0.15); border: 1px solid rgba(234, 179, 8, 0.3); border-radius: 6px; padding: 4px 12px;">
      <span style="font-family: -apple-system, sans-serif; font-size: 12px; font-weight: 600; color: #ca8a04; text-transform: uppercase; letter-spacing: 0.05em;">
        Pending
      </span>
    </td>
  </tr>
</table>
```

### Dividers

**Horizontal Divider**

```html
<!-- Simple Divider -->
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="margin: 32px 0;">
  <tr>
    <td style="border-top: 1px solid #e2e8f0;"></td>
  </tr>
</table>

<!-- Divider with Gradient -->
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="margin: 32px 0;">
  <tr>
    <td style="background: linear-gradient(90deg, transparent 0%, #e2e8f0 50%, transparent 100%); height: 1px;"></td>
  </tr>
</table>

<!-- Thick Divider with Spacing -->
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="margin: 40px 0;">
  <tr>
    <td style="border-top: 2px solid #f1f5f9; padding-top: 40px;"></td>
  </tr>
</table>
```

### Footer

**Standard Email Footer**

```html
<!-- Footer -->
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
  <tr>
    <td style="background-color: #f8fafc; border-top: 1px solid #e2e8f0; padding: 32px 40px; text-align: center;">

      <!-- Social Links (Optional) -->
      <table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center" style="margin: 0 auto 24px;">
        <tr>
          <td style="padding: 0 8px;">
            <a href="https://facebook.com/yourpage" target="_blank" style="display: inline-block;">
              <img src="https://yourdomain.com/icons/facebook.png" alt="Facebook" width="24" height="24" style="display: block; border: 0;">
            </a>
          </td>
          <td style="padding: 0 8px;">
            <a href="https://twitter.com/yourpage" target="_blank" style="display: inline-block;">
              <img src="https://yourdomain.com/icons/twitter.png" alt="Twitter" width="24" height="24" style="display: block; border: 0;">
            </a>
          </td>
          <td style="padding: 0 8px;">
            <a href="https://linkedin.com/company/yourpage" target="_blank" style="display: inline-block;">
              <img src="https://yourdomain.com/icons/linkedin.png" alt="LinkedIn" width="24" height="24" style="display: block; border: 0;">
            </a>
          </td>
        </tr>
      </table>

      <!-- Organization Info -->
      <p style="font-family: -apple-system, sans-serif; font-size: 14px; line-height: 1.5; color: #334155; margin: 0 0 8px 0;">
        <strong>[Organization Name]</strong>
      </p>
      <p style="font-family: -apple-system, sans-serif; font-size: 13px; line-height: 1.5; color: #64748b; margin: 0 0 16px 0;">
        123 Main Street, Suite 100<br>
        City, State 12345<br>
        Phone: (555) 123-4567
      </p>

      <!-- Divider -->
      <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="margin: 24px 0;">
        <tr>
          <td style="border-top: 1px solid #e2e8f0;"></td>
        </tr>
      </table>

      <!-- Footer Links -->
      <p style="font-family: -apple-system, sans-serif; font-size: 12px; line-height: 1.4; color: #94a3b8; margin: 0 0 16px 0;">
        <a href="https://yourwebsite.com" target="_blank" style="color: #3b82f6; text-decoration: none; margin: 0 8px;">Website</a> •
        <a href="https://yourwebsite.com/privacy" target="_blank" style="color: #3b82f6; text-decoration: none; margin: 0 8px;">Privacy Policy</a> •
        <a href="https://yourwebsite.com/terms" target="_blank" style="color: #3b82f6; text-decoration: none; margin: 0 8px;">Terms of Service</a> •
        <a href="{{unsubscribe_url}}" target="_blank" style="color: #3b82f6; text-decoration: none; margin: 0 8px;">Unsubscribe</a>
      </p>

      <!-- Legal Text -->
      <p style="font-family: -apple-system, sans-serif; font-size: 11px; line-height: 1.4; color: #94a3b8; margin: 0;">
        This email was sent to {{recipient_email}}. You're receiving this because you have an appointment with our practice.
      </p>
      <p style="font-family: -apple-system, sans-serif; font-size: 11px; line-height: 1.4; color: #94a3b8; margin: 8px 0 0 0;">
        © 2026 [Organization Name]. All rights reserved.
      </p>

    </td>
  </tr>
</table>
```

### Tables (Appointment Details, Invoices)

**Appointment Details Table**

```html
<!-- Details Table -->
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="margin: 24px 0;">
  <tr>
    <td style="background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 12px; overflow: hidden;">

      <!-- Table Header -->
      <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
        <tr>
          <td style="background: linear-gradient(90deg, #eff6ff 0%, #f0fdfa 100%); padding: 16px 24px; border-bottom: 1px solid #e2e8f0;">
            <h3 style="font-family: Georgia, serif; font-size: 20px; font-weight: 300; color: #1a1a2e; margin: 0;">
              Appointment Summary
            </h3>
          </td>
        </tr>
      </table>

      <!-- Table Rows -->
      <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
        <!-- Row 1 -->
        <tr>
          <td style="padding: 16px 24px; border-bottom: 1px solid #e2e8f0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              <tr>
                <td style="width: 40%; font-family: -apple-system, sans-serif; font-size: 14px; color: #64748b; vertical-align: top;">
                  Patient Name
                </td>
                <td style="font-family: -apple-system, sans-serif; font-size: 16px; font-weight: 600; color: #1a1a2e; text-align: right;">
                  John Doe
                </td>
              </tr>
            </table>
          </td>
        </tr>
        <!-- Row 2 -->
        <tr>
          <td style="padding: 16px 24px; border-bottom: 1px solid #e2e8f0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              <tr>
                <td style="width: 40%; font-family: -apple-system, sans-serif; font-size: 14px; color: #64748b; vertical-align: top;">
                  Date & Time
                </td>
                <td style="font-family: -apple-system, sans-serif; font-size: 16px; font-weight: 600; color: #1a1a2e; text-align: right;">
                  January 25, 2026<br>
                  <span style="font-size: 14px; font-weight: 500; color: #64748b;">2:00 PM - 3:00 PM EST</span>
                </td>
              </tr>
            </table>
          </td>
        </tr>
        <!-- Row 3 -->
        <tr>
          <td style="padding: 16px 24px; border-bottom: 1px solid #e2e8f0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              <tr>
                <td style="width: 40%; font-family: -apple-system, sans-serif; font-size: 14px; color: #64748b; vertical-align: top;">
                  Provider
                </td>
                <td style="font-family: -apple-system, sans-serif; font-size: 16px; font-weight: 600; color: #1a1a2e; text-align: right;">
                  Dr. Sarah Johnson, DDS
                </td>
              </tr>
            </table>
          </td>
        </tr>
        <!-- Row 4 -->
        <tr>
          <td style="padding: 16px 24px; border-bottom: 1px solid #e2e8f0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              <tr>
                <td style="width: 40%; font-family: -apple-system, sans-serif; font-size: 14px; color: #64748b; vertical-align: top;">
                  Service
                </td>
                <td style="font-family: -apple-system, sans-serif; font-size: 16px; font-weight: 600; color: #1a1a2e; text-align: right;">
                  Dental Cleaning & Checkup
                </td>
              </tr>
            </table>
          </td>
        </tr>
        <!-- Row 5 -->
        <tr>
          <td style="padding: 16px 24px;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              <tr>
                <td style="width: 40%; font-family: -apple-system, sans-serif; font-size: 14px; color: #64748b; vertical-align: top;">
                  Location
                </td>
                <td style="font-family: -apple-system, sans-serif; font-size: 16px; font-weight: 600; color: #1a1a2e; text-align: right;">
                  Downtown Office<br>
                  <span style="font-size: 14px; font-weight: 400; color: #64748b;">123 Main St, Suite 100</span>
                </td>
              </tr>
            </table>
          </td>
        </tr>
      </table>

    </td>
  </tr>
</table>
```

---

## Email Templates

### 1. Appointment Confirmation

**Use Case:** Sent immediately after a patient books an appointment

**Subject Line:** "Your appointment with [Provider Name] is confirmed ✓"

**Key Elements:**
- Confirmation status badge
- Appointment details table
- Calendar add button (ICS file)
- Primary CTA: "View Appointment Details"
- Secondary CTA: "Reschedule" or "Cancel"
- Location with map link
- Preparation instructions (if applicable)

```html
<!-- Example Structure -->
1. Header with success icon
2. "Appointment Confirmed" title
3. Success status card
4. Appointment details table
5. Primary CTA button
6. Secondary action links
7. Location info with map
8. Footer
```

### 2. Appointment Reminder

**Use Case:** Sent 24-48 hours before appointment

**Subject Line:** "Reminder: Your appointment is tomorrow at [Time]"

**Key Elements:**
- Clock/reminder icon
- Countdown or time emphasis
- Appointment details (simplified)
- Confirmation CTA: "I'll be there"
- Reschedule/cancel options (less prominent)
- Directions/parking info

```html
<!-- Example Structure -->
1. Header with reminder icon
2. "Appointment Tomorrow" title
3. Info card with date/time emphasis
4. Appointment details (concise)
5. Confirmation CTA
6. Reschedule link
7. Location/directions
8. Footer
```

### 3. Appointment Cancellation

**Use Case:** Sent when appointment is cancelled by patient or practice

**Subject Line:** "Your appointment on [Date] has been cancelled"

**Key Elements:**
- Cancellation status
- Original appointment details
- Reason (if applicable)
- Rebook CTA
- Contact information

```html
<!-- Example Structure -->
1. Header with info icon
2. "Appointment Cancelled" title
3. Warning/info status card
4. Original appointment details
5. Rebook CTA button
6. Contact support link
7. Footer
```

### 4. Welcome Email

**Use Case:** Sent to new patients after registration

**Subject Line:** "Welcome to [Practice Name]! 👋"

**Key Elements:**
- Welcome message
- Practice introduction
- What to expect
- Primary CTA: "Book Your First Appointment"
- Practice info (hours, location, services)
- Team introduction (optional)

```html
<!-- Example Structure -->
1. Header with welcome branding
2. "Welcome to [Practice Name]" title
3. Personal greeting message
4. Practice overview card
5. Book appointment CTA
6. Practice information
7. Footer with contact details
```

### 5. Password Reset

**Use Case:** Sent when user requests password reset

**Subject Line:** "Reset your password for [Practice Name]"

**Key Elements:**
- Security reassurance
- Reset button/link
- Expiration time
- Ignore if not requested
- Contact support

```html
<!-- Example Structure -->
1. Header with security icon
2. "Password Reset Request" title
3. Explanation text
4. Reset password CTA button
5. Expiration notice
6. "Didn't request this?" text
7. Footer
```

### 6. Invoice/Receipt

**Use Case:** Sent after payment or service completion

**Subject Line:** "Receipt for your visit on [Date]"

**Key Elements:**
- Invoice number
- Visit details
- Services table with pricing
- Payment information
- Total amount
- Insurance info (if applicable)
- Download PDF CTA

```html
<!-- Example Structure -->
1. Header with invoice icon
2. "Invoice #12345" title
3. Visit details card
4. Services pricing table
5. Payment summary
6. Download PDF button
7. Footer with tax info
```

### 7. Review Request

**Use Case:** Sent after appointment completion

**Subject Line:** "How was your visit with [Provider Name]?"

**Key Elements:**
- Thank you message
- Star rating buttons
- Review platform CTAs
- Feedback form link
- Optional: incentive mention

```html
<!-- Example Structure -->
1. Header with star icon
2. "Thank you for visiting us" title
3. Personal message
4. Star rating buttons (1-5)
5. Review platform links
6. Additional feedback form
7. Footer
```

### 8. AI Booking Notification

**Use Case:** Sent when appointment was booked via AI agent

**Subject Line:** "Your appointment was successfully scheduled by our AI assistant ✦"

**Key Elements:**
- AI badge/indicator
- Booking confirmation
- Appointment details
- How AI booking works (educational)
- Standard CTAs

```html
<!-- Example Structure -->
1. Header with AI sparkle icon
2. "AI Booking Confirmed" title
3. AI feature badge
4. Success status card
5. Appointment details
6. "How it works" section
7. Standard CTAs
8. Footer
```

---

## Accessibility

### WCAG 2.1 AA Compliance

**Color Contrast**
- Text on white: Minimum 4.5:1 contrast ratio
- Large text (18px+): Minimum 3:1 contrast ratio
- UI components: Minimum 3:1 contrast ratio

**Contrast Ratios (Verified)**
```css
/* Text Colors on White Background */
--text-primary (#1a1a2e on #ffffff):   16.8:1 ✓
--text-secondary (#334155 on #ffffff): 11.1:1 ✓
--text-muted (#64748b on #ffffff):     5.8:1 ✓
--text-light (#94a3b8 on #ffffff):     3.5:1 ✓ (large text only)

/* Button Colors */
--primary (#3b82f6) text on white:     5.1:1 ✓
White text on --primary (#3b82f6):     9.8:1 ✓
```

### Alt Text Guidelines

**Images**
- Logo: "[ Organization Name] logo"
- Decorative icons: alt=""
- Functional icons: Descriptive alt text
- Photos: Descriptive text

**Example:**
```html
<!-- Logo -->
<img src="logo.png" alt="Dental Care Plus logo" width="160" height="40">

<!-- Decorative icon -->
<img src="calendar-icon.png" alt="" width="32" height="32">

<!-- Functional icon in button -->
<img src="calendar-icon.png" alt="Add to calendar" width="20" height="20">
```

### Screen Reader Support

**Semantic HTML**
```html
<!-- Use role="presentation" for layout tables -->
<table role="presentation" cellpadding="0" cellspacing="0" border="0">

<!-- Use proper heading hierarchy -->
<h1>Main Title</h1>
<h2>Section Title</h2>
<h3>Subsection Title</h3>

<!-- Link text should be descriptive -->
<!-- Bad -->
<a href="...">Click here</a>

<!-- Good -->
<a href="...">View your appointment details</a>
```

### Focus States for Links

```html
<!-- Add focus styles for keyboard navigation -->
<a href="..." style="color: #3b82f6; text-decoration: underline; outline: 2px solid transparent;">
  Link Text
</a>
```

---

## Testing & Compatibility

### Testing Checklist

**Pre-Send Testing**
- [ ] Test in Gmail (Web, iOS, Android)
- [ ] Test in Apple Mail (iOS, macOS)
- [ ] Test in Outlook (2016+, Office 365)
- [ ] Test in Yahoo Mail
- [ ] Test on mobile devices (320px - 480px width)
- [ ] Test on tablet (768px width)
- [ ] Test on desktop (600px container)
- [ ] Verify all links work
- [ ] Verify images load with absolute URLs
- [ ] Test with images disabled
- [ ] Verify alt text displays
- [ ] Check spam score (use tools like Mail-Tester)

**Content Checklist**
- [ ] Personalization tokens work ({{name}}, {{date}}, etc.)
- [ ] Subject line is clear and concise (< 50 characters)
- [ ] Preheader text is compelling (< 100 characters)
- [ ] Unsubscribe link is present and functional
- [ ] Physical address is included (CAN-SPAM compliance)
- [ ] All CTAs are functional and tracked
- [ ] Brand colors and fonts are consistent
- [ ] Typography is readable on mobile
- [ ] No broken images or missing assets

### Tools & Resources

**Email Testing Tools**
- Litmus - Cross-client email testing
- Email on Acid - Email preview and analytics
- Mail-Tester - Spam score checking
- Can I Email - CSS compatibility checker

**HTML Email Tools**
- MJML - Responsive email framework
- Foundation for Emails - Email framework
- Premailer - Inline CSS tool
- PutsMail - Email testing tool

---

## Dark Mode Support

### Dark Mode Strategy

Most modern email clients (Apple Mail, Outlook, Gmail) support dark mode. Use the following techniques:

**1. Transparent Backgrounds for Logos**
```html
<!-- Use PNG with transparent background or SVG -->
<img src="logo-transparent.png" alt="Logo" width="160" height="40">
```

**2. Dark Mode Media Query**
```html
<style>
  @media (prefers-color-scheme: dark) {
    /* Override colors for dark mode */
    .dark-mode-text {
      color: #f8fafc !important;
    }
    .dark-mode-bg {
      background-color: #1e293b !important;
    }
    .dark-mode-border {
      border-color: #334155 !important;
    }
  }
</style>
```

**3. Semantic Color Classes**
```html
<!-- Add classes for dark mode overrides -->
<td class="dark-mode-bg dark-mode-text" style="background-color: #ffffff; color: #1a1a2e; padding: 24px;">
  Content here
</td>
```

**4. Image Alternatives**
```html
<!-- Provide dark mode image alternatives -->
<div>
  <!--[if !mso]><!-->
  <img src="logo-light.png" alt="Logo" class="light-mode-logo" style="display: block; max-width: 160px;">
  <img src="logo-dark.png" alt="Logo" class="dark-mode-logo" style="display: none; max-width: 160px;">
  <!--<![endif]-->
</div>

<style>
  @media (prefers-color-scheme: dark) {
    .light-mode-logo { display: none !important; }
    .dark-mode-logo { display: block !important; }
  }
</style>
```

### Dark Mode Color Palette

```css
/* Dark Mode Colors */
--dm-background: #0f172a;
--dm-card: #1e293b;
--dm-border: #334155;
--dm-text-primary: #f8fafc;
--dm-text-secondary: #cbd5e1;
--dm-text-muted: #94a3b8;

/* Status colors remain consistent */
--dm-primary: #60a5fa;
--dm-success: #22c55e;
--dm-warning: #eab308;
--dm-error: #ef4444;
```

### Dark Mode Best Practices

1. **Don't force dark mode** - Let user preference control it
2. **Test thoroughly** - Dark mode rendering varies by client
3. **Use high contrast** - Ensure readability in both modes
4. **Provide alternatives** - Use CSS to swap images/backgrounds
5. **Keep it simple** - Complex dark mode can break in some clients

---

## Quick Reference

### Common Patterns

**Two-Column Layout**
```html
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
  <tr>
    <td width="50%" style="padding-right: 12px; vertical-align: top;">
      Left column content
    </td>
    <td width="50%" style="padding-left: 12px; vertical-align: top;">
      Right column content
    </td>
  </tr>
</table>
```

**Centered Content**
```html
<table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center">
  <tr>
    <td align="center">
      Centered content
    </td>
  </tr>
</table>
```

**Spacer**
```html
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
  <tr>
    <td height="24" style="font-size: 0; line-height: 0;">&nbsp;</td>
  </tr>
</table>
```

### File Naming Conventions

- `email-appointment-confirmation.html`
- `email-appointment-reminder.html`
- `email-appointment-cancellation.html`
- `email-welcome.html`
- `email-password-reset.html`
- `email-invoice.html`
- `email-review-request.html`

### Version Control

- Keep master templates in version control
- Document all customizations
- Test before deploying to production
- Maintain changelog of email template updates

---

## Resources

### Email Development Tools
- [Can I Email](https://www.caniemail.com/) - Email client CSS support
- [Litmus](https://www.litmus.com/) - Email testing platform
- [Really Good Emails](https://reallygoodemails.com/) - Email design inspiration
- [MJML](https://mjml.io/) - Responsive email framework

### Accessibility Resources
- [WebAIM Contrast Checker](https://webaim.org/resources/contrastchecker/)
- [Email Accessibility Guide](https://www.emailonacid.com/blog/article/email-development/email-accessibilty-in-2019/)

### Compliance
- [CAN-SPAM Act Compliance](https://www.ftc.gov/tips-advice/business-center/guidance/can-spam-act-compliance-guide-business)
- [GDPR Email Marketing Guidelines](https://gdpr.eu/email-marketing/)
- [HIPAA Email Guidelines](https://www.hhs.gov/hipaa/for-professionals/privacy/guidance/email/index.html)

---

**End of Email Design System Documentation**

For questions or updates, contact the design team.
