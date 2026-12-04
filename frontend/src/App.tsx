import { Navigate, Route, Routes } from 'react-router';
import { useAuth } from './lib/auth';
import { Loading } from './components/common';
import Layout from './components/Layout';
import LoginPage from './pages/LoginPage';
import PasswordPage from './pages/PasswordPage';
import DashboardPage from './pages/DashboardPage';
import ApplicationsPage from './pages/ApplicationsPage';
import ApplicationFormPage from './pages/ApplicationFormPage';
import ApplicationDetailPage from './pages/ApplicationDetailPage';
import VersionFormPage from './pages/VersionFormPage';
import VersionsPage from './pages/VersionsPage';
import IssuesPage from './pages/IssuesPage';
import SearchPage from './pages/SearchPage';
import UsersPage from './pages/UsersPage';
import TenantsPage from './pages/TenantsPage';
import AdminUsersPage from './pages/AdminUsersPage';
import SettingsPage from './pages/SettingsPage';

export default function App() {
  const { me, loading } = useAuth();
  if (loading) return <Loading />;
  if (!me) {
    return (
      <Routes>
        <Route path="*" element={<LoginPage />} />
      </Routes>
    );
  }
  if (me.must_change_password) return <PasswordPage forced />;

  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<DashboardPage />} />
        <Route path="applications" element={<ApplicationsPage />} />
        <Route path="applications/new" element={<ApplicationFormPage />} />
        <Route path="applications/:appId" element={<ApplicationDetailPage />} />
        <Route path="applications/:appId/edit" element={<ApplicationFormPage />} />
        <Route path="applications/:appId/versions/new" element={<VersionFormPage />} />
        <Route path="applications/:appId/versions/:versionId/edit" element={<VersionFormPage />} />
        <Route path="versions" element={<VersionsPage />} />
        <Route path="issues" element={<IssuesPage />} />
        <Route path="search" element={<SearchPage />} />
        <Route path="users" element={<UsersPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="password" element={<PasswordPage />} />
        <Route path="admin/tenants" element={<TenantsPage />} />
        <Route path="admin/users" element={<AdminUsersPage />} />
        <Route path="login" element={<Navigate to="/" replace />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
