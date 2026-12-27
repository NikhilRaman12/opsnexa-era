import { useEffect, useState } from 'react';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { apiFetch, getStoredUser } from './api';
import { Layout } from './components/Layout';
import type { UserInfo } from './types';
import { CommandCentre } from './pages/CommandCentre';
import { Incidents } from './pages/Incidents';
import { AgentControl } from './pages/AgentControl';
import { InvestigationWorkspace } from './pages/InvestigationWorkspace';
import { OwnershipIntel } from './pages/OwnershipIntel';
import { Tickets } from './pages/Tickets';
import { IrysExplorer } from './pages/IrysExplorer';
import { KnowledgeCentre } from './pages/KnowledgeCentre';
import { ScenariosLab } from './pages/ScenariosLab';
import { IntegrationsSettings } from './pages/IntegrationsSettings';

export function App() {
  const [user, setUser] = useState<UserInfo | null>(getStoredUser());
  const [health, setHealth] = useState<any>(null);

  useEffect(() => {
    apiFetch('/health').then(setHealth).catch(() => setHealth({ status: 'degraded' }));
  }, []);

  return (
    <BrowserRouter>
      <Layout user={user} onAuthChange={setUser} health={health}>
        <Routes>
          <Route path="/" element={<CommandCentre />} />
          <Route path="/incidents" element={<Incidents />} />
          <Route path="/incidents/:id" element={<InvestigationWorkspace />} />
          <Route path="/agents" element={<AgentControl />} />
          <Route path="/ownership" element={<OwnershipIntel />} />
          <Route path="/tickets" element={<Tickets />} />
          <Route path="/irys" element={<IrysExplorer />} />
          <Route path="/knowledge" element={<KnowledgeCentre />} />
          <Route path="/lab" element={<ScenariosLab />} />
          <Route path="/settings" element={<IntegrationsSettings />} />
        </Routes>
      </Layout>
    </BrowserRouter>
  );
}

export default App;
