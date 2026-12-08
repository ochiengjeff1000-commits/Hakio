import { Route, Routes } from "react-router-dom";
import { RedirectIfAuthed, RequireAuth } from "./components/RouteGuards";
import { AppLayout } from "./layouts/AppLayout";
import { PublicLayout } from "./layouts/PublicLayout";
import Landing from "./pages/Landing";
import { RegisterChoice, RegisterIndividual } from "./pages/RegisterIndividual";
import RegisterBusiness from "./pages/RegisterBusiness";
import Login from "./pages/Login";
import VerifyEmail from "./pages/VerifyEmail";
import { ForgotPassword, ResetPassword } from "./pages/PasswordReset";
import Recover from "./pages/Recover";
import Dashboard from "./pages/Dashboard";
import Profile from "./pages/Profile";
import Security from "./pages/Security";
import OrganizationPage from "./pages/Organization";
import VerificationPage from "./pages/Verification";
import Notifications from "./pages/Notifications";
import Settings from "./pages/Settings";
import { Legal } from "./pages/Legal";
import PassportPage, { CheckProduct } from "./pages/Passport";
import { Browse, ListingPage, SellerPublic } from "./pages/Marketplace";
import Products, { RegisterProduct } from "./pages/Products";
import ProductDetailPage from "./pages/ProductDetail";
import Sell from "./pages/Sell";
import Orders from "./pages/Orders";
import Messages from "./pages/Messages";
import Billing from "./pages/Billing";
import Staff from "./pages/Staff";
import { LanguageSync } from "./components/LanguageSwitcher";
import Scan from "./pages/Scan";
import { SupportChat } from "./components/AIBits";
import { useI18n } from "./i18n";
import { NotFound } from "./pages/NotFound";

export default function App() {
  const { lang } = useI18n();
  return (
    <>
    <LanguageSync />
    <SupportChat lang={lang} />
    <Routes>
      <Route element={<PublicLayout />}>
        <Route path="/" element={<Landing />} />
        <Route element={<RedirectIfAuthed />}>
          <Route path="/register" element={<RegisterChoice />} />
          <Route path="/register/individual" element={<RegisterIndividual />} />
          <Route path="/register/business" element={<RegisterBusiness />} />
          <Route path="/login" element={<Login />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/reset-password" element={<ResetPassword />} />
          <Route path="/recover" element={<Recover />} />
        </Route>
        <Route path="/check" element={<CheckProduct />} />
        <Route path="/scan" element={<Scan />} />
        <Route path="/p/:code" element={<PassportPage />} />
        <Route path="/marketplace" element={<Browse />} />
        <Route path="/marketplace/:id" element={<ListingPage />} />
        <Route path="/sellers/:username" element={<SellerPublic />} />
        <Route path="/legal/terms" element={<Legal kind="terms" />} />
        <Route path="/legal/privacy" element={<Legal kind="privacy" />} />
        <Route path="/verify-email" element={<VerifyEmail />} />
        <Route path="*" element={<NotFound />} />
      </Route>
      <Route path="/app" element={<RequireAuth />}>
        <Route element={<AppLayout />}>
          <Route index element={<Dashboard />} />
          <Route path="products" element={<Products />} />
          <Route path="products/new" element={<RegisterProduct />} />
          <Route path="products/:id" element={<ProductDetailPage />} />
          <Route path="reports" element={<Products />} />
          <Route path="sell" element={<Sell />} />
          <Route path="orders" element={<Orders />} />
          <Route path="messages" element={<Messages />} />
          <Route path="billing" element={<Billing />} />
          <Route path="staff" element={<Staff />} />
          <Route path="profile" element={<Profile />} />
          <Route path="security" element={<Security />} />
          <Route path="organization" element={<OrganizationPage />} />
          <Route path="verification" element={<VerificationPage />} />
          <Route path="notifications" element={<Notifications />} />
          <Route path="settings" element={<Settings />} />
          <Route path="*" element={<NotFound inApp />} />
        </Route>
      </Route>
    </Routes>
    </>
  );
}
