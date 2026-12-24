import { lazy } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { Layout } from './components/Layout';
const Dashboard = lazy(() => import('./pages/Dashboard').then((module) => ({ default: module.Dashboard })));
const ChatPage = lazy(() => import('./pages/ChatPage').then((module) => ({ default: module.ChatPage })));
const TasksPage = lazy(() => import('./pages/TasksPage').then((module) => ({ default: module.TasksPage })));
const AutomationsPage = lazy(() => import('./pages/AutomationsPage').then((module) => ({ default: module.AutomationsPage })));
const MemoryPage = lazy(() => import('./pages/MemoryPage').then((module) => ({ default: module.MemoryPage })));
const LegalPage = lazy(() => import('./pages/LegalPage').then((module) => ({ default: module.LegalPage })));
const DocumentsPage = lazy(() => import('./pages/DocumentsPage').then((module) => ({ default: module.DocumentsPage })));
const EngineeringPage = lazy(() => import('./pages/EngineeringPage').then((module) => ({ default: module.EngineeringPage })));
const PlanningPage = lazy(() => import('./pages/PlanningPage').then((module) => ({ default: module.PlanningPage })));
const ReversePage = lazy(() => import('./pages/ReversePage').then((module) => ({ default: module.ReversePage })));
const AnatomiaPage = lazy(() => import('./pages/AnatomiaPage').then((module) => ({ default: module.AnatomiaPage })));
const JogoPage = lazy(() => import('./pages/JogoPage').then((module) => ({ default: module.JogoPage })));
const LeanPage = lazy(() => import('./pages/LeanPage').then((module) => ({ default: module.LeanPage })));
const AgencyPage = lazy(() => import('./pages/AgencyPage').then((module) => ({ default: module.AgencyPage })));
const EstudioPage = lazy(() => import('./pages/EstudioPage').then((module) => ({ default: module.EstudioPage })));
const TastePage = lazy(() => import('./pages/TastePage').then((module) => ({ default: module.TastePage })));
const EstudoPage = lazy(() => import('./pages/EstudoPage').then((module) => ({ default: module.EstudoPage })));
const MaquinaPage = lazy(() => import('./pages/MaquinaPage').then((module) => ({ default: module.MaquinaPage })));
const PanoramaPage = lazy(() => import('./pages/PanoramaPage').then((module) => ({ default: module.PanoramaPage })));
const DiagramPage = lazy(() => import('./pages/DiagramPage').then((module) => ({ default: module.DiagramPage })));
const CuradoriaPage = lazy(() => import('./pages/CuradoriaPage').then((module) => ({ default: module.CuradoriaPage })));
const MarketingPage = lazy(() => import('./pages/MarketingPage').then((module) => ({ default: module.MarketingPage })));
const CienciaPage = lazy(() => import('./pages/CienciaPage').then((module) => ({ default: module.CienciaPage })));
const ConfiancaPage = lazy(() => import('./pages/ConfiancaPage').then((module) => ({ default: module.ConfiancaPage })));
const ContextoPage = lazy(() => import('./pages/ContextoPage').then((module) => ({ default: module.ContextoPage })));
const SelecaoPage = lazy(() => import('./pages/SelecaoPage').then((module) => ({ default: module.SelecaoPage })));
const RevisaoPage = lazy(() => import('./pages/RevisaoPage').then((module) => ({ default: module.RevisaoPage })));
const SubmissaoPage = lazy(() => import('./pages/SubmissaoPage').then((module) => ({ default: module.SubmissaoPage })));
const MemoriaPage = lazy(() => import('./pages/MemoriaPage').then((module) => ({ default: module.MemoriaPage })));
const PortabilidadePage = lazy(() => import('./pages/PortabilidadePage').then((module) => ({ default: module.PortabilidadePage })));
const ContinuidadePage = lazy(() => import('./pages/ContinuidadePage').then((module) => ({ default: module.ContinuidadePage })));
const SistemaPage = lazy(() => import('./pages/SistemaPage').then((module) => ({ default: module.SistemaPage })));
const EvolucaoPage = lazy(() => import('./pages/EvolucaoPage').then((module) => ({ default: module.EvolucaoPage })));
const DistilarPage = lazy(() => import('./pages/DistilarPage').then((module) => ({ default: module.DistilarPage })));
const CareerPage = lazy(() => import('./pages/CareerPage').then((module) => ({ default: module.CareerPage })));
const NavegadorPage = lazy(() => import('./pages/NavegadorPage').then((module) => ({ default: module.NavegadorPage })));
const EscritorioPage = lazy(() => import('./pages/EscritorioPage').then((module) => ({ default: module.EscritorioPage })));
const EstacaoPage = lazy(() => import('./pages/EstacaoPage').then((module) => ({ default: module.EstacaoPage })));
const SkillsPage = lazy(() => import('./pages/SkillsPage').then((module) => ({ default: module.SkillsPage })));
const AgentePage = lazy(() => import('./pages/AgentePage').then((module) => ({ default: module.AgentePage })));
const ConselhoIAPage = lazy(() => import('./pages/ConselhoIAPage').then((module) => ({ default: module.ConselhoIAPage })));
const GuiaPage = lazy(() => import('./pages/GuiaPage').then((module) => ({ default: module.GuiaPage })));
const SettingsPage = lazy(() => import('./pages/SettingsPage').then((module) => ({ default: module.SettingsPage })));
const MakerPage = lazy(() => import('./pages/MakerPage').then((module) => ({ default: module.MakerPage })));
const GestosPage = lazy(() => import('./pages/GestosPage'));

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="conversa" element={<ChatPage />} />
        <Route path="tarefas" element={<TasksPage />} />
        <Route path="automacoes" element={<AutomationsPage />} />
        <Route path="memoria" element={<MemoryPage />} />
        <Route path="leis" element={<LegalPage />} />
        <Route path="documentos" element={<DocumentsPage />} />
        <Route path="engenharia" element={<EngineeringPage />} />
        <Route path="planejamento" element={<PlanningPage />} />
        <Route path="reversa" element={<ReversePage />} />
        <Route path="anatomia" element={<AnatomiaPage />} />
        <Route path="jogo" element={<JogoPage />} />
        <Route path="maker" element={<MakerPage />} />
        <Route path="lean" element={<LeanPage />} />
        <Route path="agencia" element={<AgencyPage />} />
        <Route path="estudio" element={<EstudioPage />} />
        <Route path="direcao" element={<TastePage />} />
        <Route path="estudo" element={<EstudoPage />} />
        <Route path="maquina" element={<MaquinaPage />} />
        <Route path="gestos" element={<GestosPage />} />
        <Route path="panorama" element={<PanoramaPage />} />
        <Route path="diagramas" element={<DiagramPage />} />
        <Route path="curadoria" element={<CuradoriaPage />} />
        <Route path="marketing" element={<MarketingPage />} />
        <Route path="ciencia" element={<CienciaPage />} />
        <Route path="confianca" element={<ConfiancaPage />} />
        <Route path="contexto" element={<ContextoPage />} />
        <Route path="selecao" element={<SelecaoPage />} />
        <Route path="revisao" element={<RevisaoPage />} />
        <Route path="submissao" element={<SubmissaoPage />} />
        <Route path="memoria-ia" element={<MemoriaPage />} />
        <Route path="portabilidade" element={<PortabilidadePage />} />
        <Route path="continuidade" element={<ContinuidadePage />} />
        <Route path="sistema" element={<SistemaPage />} />
        <Route path="evolucao" element={<EvolucaoPage />} />
        <Route path="pessoa" element={<DistilarPage />} />
        <Route path="carreira" element={<CareerPage />} />
        <Route path="navegador" element={<NavegadorPage />} />
        <Route path="escritorio" element={<EscritorioPage />} />
        <Route path="estacao" element={<EstacaoPage />} />
        <Route path="skills" element={<SkillsPage />} />
        <Route path="agente" element={<AgentePage />} />
        <Route path="conselho-ia" element={<ConselhoIAPage />} />
        <Route path="guia" element={<GuiaPage />} />
        <Route path="configuracoes" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
