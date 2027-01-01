import { useCallback, useEffect, useRef, useState } from "react";
import AuthGate from "./components/AuthGate.jsx";
import Topbar from "./components/Topbar.jsx";
import PipelineBar from "./components/PipelineBar.jsx";
import OverviewTab from "./components/OverviewTab.jsx";
import UploadTab from "./components/UploadTab.jsx";
import ResultsTab from "./components/ResultsTab.jsx";
import CitizenComplaintsTab from "./components/CitizenComplaintsTab.jsx";
import DatabaseTab from "./components/DatabaseTab.jsx";
import OfficialWorkflowTab from "./components/OfficialWorkflowTab.jsx";
import MapAnalyticsTab from "./components/MapAnalyticsTab.jsx";
import AuthorityTab from "./components/AuthorityTab.jsx";
import AdminTab from "./components/AdminTab.jsx";
import ProfileTab from "./components/ProfileTab.jsx";
import Toast from "./components/Toast.jsx";

export default function App() {
  const [authChecked, setAuthChecked] = useState(false);
  const [user, setUser] = useState(null);
  const [activeTab, setActiveTab] = useState("overview");

  const [stats, setStats] = useState({});
  const [analytics, setAnalytics] = useState(null);
  const [samples, setSamples] = useState([]);
  const [inspections, setInspections] = useState([]);
  const [complaints, setComplaints] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [activeInspection, setActiveInspection] = useState(null);
  const [pipelineRecord, setPipelineRecord] = useState(null);
  const [toastMsg, setToastMsg] = useState("");

  const toastTimerRef = useRef(null);
  const pollRef = useRef(null);

  const toast = useCallback((msg) => {
    setToastMsg(msg);
    if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    toastTimerRef.current = setTimeout(() => setToastMsg(""), 3500);
  }, []);

  const stopPolling = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  const loadStats = useCallback(async () => {
    try {
      const r = await fetch("/api/stats");
      if (r.ok) setStats(await r.json());
    } catch (_) {}
  }, []);

  const loadAnalytics = useCallback(async () => {
    try {
      const r = await fetch("/api/analytics");
      if (r.ok) setAnalytics(await r.json());
    } catch (_) {}
  }, []);

  const loadSamples = useCallback(async () => {
    try {
      const r = await fetch("/api/samples");
      if (r.ok) {
        const d = await r.json();
        setSamples(d.samples || []);
      }
    } catch (_) {}
  }, []);

  const loadInspections = useCallback(async () => {
    try {
      const r = await fetch("/api/inspections");
      if (r.ok) {
        const d = await r.json();
        setInspections(d.inspections || []);
      }
    } catch (_) {}
  }, []);

  const loadComplaints = useCallback(async () => {
    try {
      const r = await fetch("/api/complaints");
      if (r.ok) {
        const d = await r.json();
        setComplaints(d.complaints || []);
      }
    } catch (_) {}
  }, []);

  const loadNotifications = useCallback(async () => {
    try {
      const r = await fetch("/api/notifications");
      if (r.ok) {
        const d = await r.json();
        setNotifications(d.notifications || []);
        setUnreadCount(d.unread_count || 0);
      }
    } catch (_) {}
  }, []);

  const refreshAll = useCallback(() => {
    loadStats();
    loadInspections();
    loadComplaints();
    loadNotifications();
    if (user?.role === "official" || user?.role === "admin") {
      loadAnalytics();
    }
  }, [loadStats, loadInspections, loadComplaints, loadNotifications, loadAnalytics, user?.role]);

  const pollOnce = useCallback(
    async (id) => {
      try {
        const r = await fetch(`/api/inspections/${id}`);
        if (!r.ok) return;
        const rec = await r.json();
        setPipelineRecord(rec);
        setActiveInspection(rec);
        if (rec.status === "completed") {
          stopPolling();
          refreshAll();
          setActiveTab("results");
          toast("Inspection complete! PDF & CSV reports generated.");
        } else if (rec.status === "failed") {
          stopPolling();
          loadNotifications();
          toast(`Pipeline failed: ${rec.error || rec.message}`);
        }
      } catch (_) {}
    },
    [stopPolling, refreshAll, loadNotifications, toast]
  );

  const startPolling = useCallback(
    (id) => {
      stopPolling();
      pollOnce(id);
      pollRef.current = setInterval(() => pollOnce(id), 1100);
    },
    [stopPolling, pollOnce]
  );

  useEffect(() => {
    (async () => {
      try {
        const r = await fetch("/api/auth/me");
        if (r.ok) {
          const d = await r.json();
          setUser(d.user);
        } else {
          setUser(null);
        }
      } catch (_) {
        setUser(null);
      } finally {
        setAuthChecked(true);
      }
    })();
    return () => stopPolling();
  }, [stopPolling]);

  useEffect(() => {
    if (user) {
      loadStats();
      loadSamples();
      loadInspections();
      loadComplaints();
      loadNotifications();
      if (user.role === "official" || user.role === "admin") {
        loadAnalytics();
      }
    }
  }, [user, loadStats, loadSamples, loadInspections, loadComplaints, loadNotifications, loadAnalytics]);

  function handleSelectTab(tabId) {
    setActiveTab(tabId);
    if (tabId === "overview") refreshAll();
    if (tabId === "database" || tabId === "authority" || tabId === "workflow") loadInspections();
    if (tabId === "complaints") loadComplaints();
    if (tabId === "profile") loadNotifications();
  }

  async function handleLogout() {
    stopPolling();
    try {
      await fetch("/api/auth/logout", { method: "POST" });
    } catch (_) {}
    setUser(null);
    setActiveInspection(null);
    setPipelineRecord(null);
    setInspections([]);
    setComplaints([]);
    setNotifications([]);
    setUnreadCount(0);
    setAnalytics(null);
    setActiveTab("overview");
    toast("Signed out safely.");
  }

  async function handleOpenInspection(id) {
    try {
      const r = await fetch(`/api/inspections/${id}`);
      const rec = await r.json();
      if (!r.ok) throw new Error(rec.error || "Not found");
      setPipelineRecord(rec);
      setActiveInspection(rec);
      if (rec.status === "completed") {
        setActiveTab("results");
      } else {
        startPolling(id);
        setActiveTab("upload");
      }
    } catch (err) {
      toast(`Error: ${err.message}`);
    }
  }

  async function handleDeleteInspection(id) {
    if (
      !window.confirm(
        "Delete this inspection record, media files, and generated reports from SQLite?"
      )
    )
      return;
    try {
      const r = await fetch(`/api/inspections/${id}`, { method: "DELETE" });
      if (!r.ok) throw new Error("Delete failed");
      if (activeInspection?.id === id) {
        setActiveInspection(null);
        setPipelineRecord(null);
      }
      toast("Inspection deleted from database.");
      refreshAll();
    } catch (err) {
      toast(`Error: ${err.message}`);
    }
  }

  if (!authChecked) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-100 text-slate-600 text-sm">
        Loading workspace...
      </div>
    );
  }

  const hasResetParam = new URLSearchParams(window.location.search).has("reset_token");
  if (!user || hasResetParam) {
    return (
      <>
        <AuthGate
          onAuthenticated={(u) => {
            setUser(u);
            setActiveTab("overview");
          }}
          onToast={toast}
        />
        <Toast message={toastMsg} />
      </>
    );
  }

  const isStaff = user.role === "official" || user.role === "admin";

  return (
    <div className="min-h-screen flex flex-col bg-slate-100">
      <Topbar
        user={user}
        stats={stats}
        unreadCount={unreadCount}
        activeTab={activeTab}
        onSelectTab={handleSelectTab}
        onLogout={handleLogout}
      />

      <main className="w-full max-w-[1360px] mx-auto px-3 sm:px-6 py-4 sm:py-5 pb-12 flex flex-col gap-4 sm:gap-5 flex-1">
        {(activeTab === "upload" || activeTab === "results") && (
          <PipelineBar record={pipelineRecord} />
        )}

        {activeTab === "overview" && (
          <OverviewTab
            user={user}
            complaints={complaints}
            inspections={inspections}
            analytics={analytics}
            onNavigate={handleSelectTab}
            onOpenInspection={handleOpenInspection}
          />
        )}

        {activeTab === "upload" && (
          <UploadTab
            user={user}
            samples={samples}
            onStarted={(id) => startPolling(id)}
            onToast={toast}
          />
        )}

        {activeTab === "results" && (
          <ResultsTab
            inspection={activeInspection}
            user={user}
            onGoEmail={() => setActiveTab("authority")}
          />
        )}

        {activeTab === "complaints" && user.role === "user" && (
          <CitizenComplaintsTab
            complaints={complaints}
            onRefresh={loadComplaints}
            onOpenInspection={handleOpenInspection}
            onToast={toast}
          />
        )}

        {activeTab === "database" && isStaff && (
          <DatabaseTab
            inspections={inspections}
            user={user}
            onRefresh={refreshAll}
            onOpen={handleOpenInspection}
            onDelete={handleDeleteInspection}
          />
        )}

        {activeTab === "workflow" && isStaff && (
          <OfficialWorkflowTab
            user={user}
            inspections={inspections}
            onStatsRefresh={refreshAll}
            onOpenInspection={handleOpenInspection}
            onToast={toast}
          />
        )}

        {activeTab === "map" && isStaff && (
          <MapAnalyticsTab onOpenInspection={handleOpenInspection} />
        )}

        {activeTab === "authority" && isStaff && (
          <AuthorityTab
            user={user}
            inspections={inspections}
            activeInspectionId={activeInspection?.id}
            onSelectInspection={(id) => {
              const found = inspections.find((x) => x.id === id);
              if (found && (!activeInspection || activeInspection.id !== id)) {
                setActiveInspection(found);
              }
            }}
            onStatsRefresh={refreshAll}
            onPipelineUpdate={(rec) => {
              if (pipelineRecord?.id === rec.id) setPipelineRecord(rec);
              if (activeInspection?.id === rec.id) setActiveInspection(rec);
            }}
            onToast={toast}
          />
        )}

        {activeTab === "admin" && user.role === "admin" && (
          <AdminTab currentUser={user} onToast={toast} />
        )}

        {activeTab === "profile" && (
          <ProfileTab
            user={user}
            notifications={notifications}
            onUserUpdated={(u) => setUser(u)}
            onNotificationsRefresh={loadNotifications}
            onToast={toast}
          />
        )}
      </main>

      <Toast message={toastMsg} />
    </div>
  );
}
