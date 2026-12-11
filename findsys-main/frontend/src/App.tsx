import { Navigate, Route, Routes } from 'react-router-dom'
import AppLayout from './layouts/AppLayout'
import ProtectedRoute from './components/ProtectedRoute'
import GuestRoute from './components/GuestRoute'
import { LoginPage, RegisterPage } from './pages/AuthPages'
import ProfilePage from './pages/ProfilePage'
import ProfileWizardPage from './pages/ProfileWizardPage'
import ResourcesPage from './pages/ResourcesPage'
import RoadmapPage from './pages/RoadmapPage'
import CourseAssessmentPage from './pages/CourseAssessmentPage'

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<GuestRoute><LoginPage /></GuestRoute>} />
      <Route path="/register" element={<GuestRoute><RegisterPage /></GuestRoute>} />
      <Route element={<AppLayout />}>
        <Route index element={<ProtectedRoute><ResourcesPage /></ProtectedRoute>} />
        <Route path="/path" element={<ProtectedRoute><RoadmapPage /></ProtectedRoute>} />
        <Route path="/course-assessment/:attemptId" element={<ProtectedRoute><CourseAssessmentPage /></ProtectedRoute>} />
        <Route path="/profile" element={<ProtectedRoute><ProfilePage /></ProtectedRoute>} />
        <Route path="/profile/setup" element={<ProtectedRoute><ProfileWizardPage mode="setup" /></ProtectedRoute>} />
        <Route path="/profile/edit" element={<ProtectedRoute><ProfileWizardPage mode="edit" /></ProtectedRoute>} />
        <Route path="/resources" element={<Navigate to="/" replace />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
