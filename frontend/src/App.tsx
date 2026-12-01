import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { Toaster } from "@/components/ui/toaster";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AuthProvider } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import { ProtectedRoute } from "./components/ProtectedRoute";
import Index from "./pages/Index.tsx";
import NewProject from "./pages/NewProject.tsx";
import Pipeline from "./pages/Pipeline.tsx";
import InputPage from "./pages/Input.tsx";
import Script from "./pages/Script.tsx";
import Voice from "./pages/Voice.tsx";
import Video from "./pages/Video.tsx";
import Projects from "./pages/Projects.tsx";
import ProjectVersions from "./pages/ProjectVersions.tsx";
import Accounts from "./pages/Accounts.tsx";
import Export from "./pages/Export.tsx";
import Publish from "./pages/Publish.tsx";
import Analytics from "./pages/Analytics.tsx";
import Templates from "./pages/Templates.tsx";
import BrandKit from "./pages/BrandKit.tsx";
import Studio from "./pages/Studio";
import Repurpose from "./pages/Repurpose.tsx";
import Settings from "./pages/Settings.tsx";
import Login from "./pages/Login.tsx";
import AuthSuccess from "./pages/AuthSuccess.tsx";
import VerifyTwoFactor from "./pages/VerifyTwoFactor.tsx";
import NotFound from "./pages/NotFound.tsx";
import Share from "./pages/Share.tsx";
import { Privacy, Terms } from "./pages/Legal.tsx";

const queryClient = new QueryClient();

const App = () => (
  <QueryClientProvider client={queryClient}>
    <ThemeProvider>
      <TooltipProvider>
        <Toaster />
        <Sonner />
        <AuthProvider>
          <BrowserRouter>
            <Routes>
              <Route path="/login" element={<Login />} />
              <Route path="/privacy" element={<Privacy />} />
              <Route path="/terms" element={<Terms />} />
              <Route path="/share/:token" element={<Share />} />
              <Route path="/auth/success" element={<AuthSuccess />} />
              <Route path="/auth/verify-2fa" element={<VerifyTwoFactor />} />
              <Route path="/" element={<ProtectedRoute><Index /></ProtectedRoute>} />
              <Route path="/new-project" element={<ProtectedRoute><NewProject /></ProtectedRoute>} />
              <Route path="/pipeline/:projectId" element={<ProtectedRoute><Pipeline /></ProtectedRoute>} />
              <Route path="/input" element={<ProtectedRoute><InputPage /></ProtectedRoute>} />
              <Route path="/script" element={<ProtectedRoute><Script /></ProtectedRoute>} />
              <Route path="/voice" element={<ProtectedRoute><Voice /></ProtectedRoute>} />
              <Route path="/video" element={<ProtectedRoute><Video /></ProtectedRoute>} />
              <Route path="/projects" element={<ProtectedRoute><Projects /></ProtectedRoute>} />
              <Route path="/projects/:projectId/versions" element={<ProtectedRoute><ProjectVersions /></ProtectedRoute>} />
              <Route path="/accounts" element={<ProtectedRoute><Accounts /></ProtectedRoute>} />
              <Route path="/export" element={<ProtectedRoute><Export /></ProtectedRoute>} />
              <Route path="/publish" element={<ProtectedRoute><Publish /></ProtectedRoute>} />
              <Route path="/analytics" element={<ProtectedRoute><Analytics /></ProtectedRoute>} />
              <Route path="/templates" element={<ProtectedRoute><Templates /></ProtectedRoute>} />
              <Route path="/brand-kit" element={<ProtectedRoute><BrandKit /></ProtectedRoute>} />
              <Route path="/studio" element={<ProtectedRoute><Studio /></ProtectedRoute>} />
              <Route path="/repurpose" element={<ProtectedRoute><Repurpose /></ProtectedRoute>} />
              <Route path="/settings" element={<ProtectedRoute><Settings /></ProtectedRoute>} />
              {/* ADD ALL CUSTOM ROUTES ABOVE THE CATCH-ALL "*" ROUTE */}
              <Route path="*" element={<NotFound />} />
            </Routes>
          </BrowserRouter>
        </AuthProvider>
      </TooltipProvider>
    </ThemeProvider>
  </QueryClientProvider>
);

export default App;
