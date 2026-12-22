import { useState, useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { Handshake, Truck, FileText, Search, Activity } from 'lucide-react';
import { api } from '@/services/api';
import { CANONICAL_CROPS } from '@/constants/crops';
import TransactionValidationModal from '@/components/negotiation/TransactionValidationModal';

export default function ActiveNegotiationsPage() {
  const navigate = useNavigate();
  const [search, setSearch] = useState('');
  const [filterCrop, setFilterCrop] = useState('');
  const [filterStatus, setFilterStatus] = useState('');
  const [contractModalDeal, setContractModalDeal] = useState<any>(null);
  const [isContractModalOpen, setIsContractModalOpen] = useState(false);

  const { data: negotiationsData = [], isLoading } = useQuery({
    queryKey: ['buyer-negotiations'],
    queryFn: async () => {
      const res = await api.get('/negotiations');
      const raw = res.data?.data ?? res.data?.negotiations ?? res.data ?? [];
      return Array.isArray(raw) ? raw : [];
    },
    staleTime: 10000,
  });

  const filteredNegotiations = useMemo(() => {
    return (negotiationsData || []).filter((neg: any) => {
      if (filterCrop && (neg.crop || '').trim().toLowerCase() !== filterCrop.trim().toLowerCase()) return false;
      if (filterStatus && (neg.status || 'ACTIVE').toUpperCase() !== filterStatus) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        const hay = `${neg.crop || ''} ${neg.status || ''} ${neg.negotiation_id || neg.id || ''} ${neg.farmer_name || ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [negotiationsData, filterCrop, filterStatus, search]);

  const signedCount = useMemo(
    () => (negotiationsData || []).filter((n: any) => n.status === 'DEAL' || n.status === 'ACCEPTED').length,
    [negotiationsData]
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-slate-900 flex items-center gap-2">
            <Handshake className="text-emerald-600" size={26} /> Active Negotiations
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Track all autonomous multi-agent negotiation rooms, carriers, and executed contracts.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs bg-emerald-100 text-emerald-800 px-3 py-1.5 rounded-full font-bold flex items-center gap-1.5">
            <Activity size={13} /> {negotiationsData.length} Total Active
          </span>
          <span className="text-xs bg-slate-900 text-emerald-400 px-3 py-1.5 rounded-full font-bold">
            {signedCount} Signed
          </span>
        </div>
      </div>

      <div className="bg-white rounded-2xl shadow-sm border border-slate-100 overflow-hidden">
        <div className="p-5 border-b border-slate-100 flex flex-wrap gap-3 justify-between items-center">
          <h2 className="font-bold text-lg text-slate-800">Your Active Negotiations</h2>
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative">
              <Search size={14} className="text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                placeholder="Search crop, status, ID..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="text-sm border border-slate-200 rounded-lg pl-8 pr-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-emerald-400"
              />
            </div>
            <select
              value={filterCrop}
              onChange={(e) => setFilterCrop(e.target.value)}
              className="text-sm border border-slate-200 rounded-lg px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-emerald-400 font-medium"
            >
              <option value="">All 7 Crops</option>
              {CANONICAL_CROPS.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
            <select
              value={filterStatus}
              onChange={(e) => setFilterStatus(e.target.value)}
              className="text-sm border border-slate-200 rounded-lg px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-emerald-400 font-medium"
            >
              <option value="">All Statuses</option>
              <option value="ACTIVE">ACTIVE</option>
              <option value="COUNTER_OFFER">COUNTER_OFFER</option>
              <option value="DEAL">DEAL</option>
              <option value="ACCEPTED">ACCEPTED</option>
              <option value="ESCALATED_STORAGE">ESCALATED_STORAGE</option>
              <option value="REJECTED">REJECTED</option>
              <option value="FAILED">FAILED</option>
            </select>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-slate-500">
              <tr>
                <th className="px-5 py-3 font-medium">Crop</th>
                <th className="px-5 py-3 font-medium">Volume</th>
                <th className="px-5 py-3 font-medium">Latest Price</th>
                <th className="px-5 py-3 font-medium">Logistics / Carrier</th>
                <th className="px-5 py-3 font-medium">Status</th>
                <th className="px-5 py-3 font-medium">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {isLoading ? (
                <tr>
                  <td colSpan={6} className="p-8 text-center text-slate-400">
                    Loading negotiations...
                  </td>
                </tr>
              ) : filteredNegotiations.length === 0 ? (
                <tr>
                  <td colSpan={6} className="p-10 text-center text-slate-400">
                    <p className="font-semibold text-slate-600 mb-1">No negotiations found</p>
                    <p className="text-xs">Try adjusting filters or start a negotiation from Active Listings.</p>
                  </td>
                </tr>
              ) : (
                filteredNegotiations.map((neg: any) => {
                  let tp: any = neg.transport_plan;
                  if (typeof tp === 'string' && tp.startsWith('{')) {
                    try { tp = JSON.parse(tp); } catch { tp = null; }
                  }
                  const negId = neg.negotiation_id || neg.id;

                  return (
                    <tr key={negId} className="hover:bg-slate-50/50 transition">
                      <td className="px-5 py-4 font-medium text-slate-800">
                        <div className="flex flex-col">
                          <span className="font-bold text-slate-900">{neg.crop || 'Soybean'}</span>
                          {(neg.listing_id || neg.requirement_id) && (
                            <span className="text-[10px] text-slate-400 font-mono">
                              Lot #{(neg.listing_id || neg.requirement_id).substring(0, 8)}
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="px-5 py-4 text-slate-600">
                        {Number(neg.quantity || 0).toLocaleString()} kg
                      </td>
                      <td className="px-5 py-4 font-medium text-emerald-600">
                        ₹{neg.final_price || neg.current_offer || neg.market_price || neg.min_price || neg.target_price || 0}/kg
                      </td>
                      <td className="px-5 py-4">
                        {tp ? (
                          <div className="flex flex-col">
                            <span className="font-semibold text-slate-800 text-xs flex items-center gap-1">
                              <Truck size={12} className="text-emerald-600" />
                              {tp.vehicle_name || tp.agent || 'Assigned Carrier'}
                            </span>
                            <span className="text-[10px] text-slate-500 font-medium">
                              ₹{(tp.cost || tp.agreed_price || 0).toLocaleString()} • {tp.distance || tp.distance_km || '0'} km
                            </span>
                          </div>
                        ) : neg.status === 'DEAL' || neg.status === 'ACCEPTED' ? (
                          <span className="text-[11px] text-slate-400 italic">Dispatch Scheduled</span>
                        ) : (
                          <span className="text-[11px] text-slate-400">Coordinating...</span>
                        )}
                      </td>
                      <td className="px-5 py-4">
                        <span
                          className={`px-2.5 py-1 text-xs rounded-full font-medium ${
                            neg.status === 'DEAL' || neg.status === 'ACCEPTED'
                              ? 'bg-emerald-100 text-emerald-700'
                              : neg.status === 'NO_DEAL' || neg.status === 'FAILED'
                              ? 'bg-red-100 text-red-700'
                              : 'bg-blue-100 text-blue-700'
                          }`}
                        >
                          {neg.status || 'ACTIVE'}
                        </span>
                      </td>
                      <td className="px-5 py-4 flex items-center flex-wrap gap-2">
                        <button
                          onClick={() => navigate(`/negotiations/${negId}`)}
                          className="text-blue-600 font-bold hover:underline text-xs cursor-pointer"
                        >
                          View Room
                        </button>
                        {(neg.status === 'DEAL' || neg.status === 'ACCEPTED') && (
                          <button
                            onClick={() => {
                              setContractModalDeal(neg);
                              setIsContractModalOpen(true);
                            }}
                            className="text-emerald-700 font-bold hover:underline text-xs flex items-center gap-1 bg-emerald-50 hover:bg-emerald-100 px-2 py-1 rounded-md border border-emerald-200 transition cursor-pointer"
                          >
                            <FileText size={11} /> Contract
                          </button>
                        )}
                        {tp && (
                          <button
                            onClick={() => navigate('/dashboard/transport')}
                            className="text-emerald-600 font-semibold hover:underline text-xs flex items-center gap-0.5 ml-1 cursor-pointer"
                          >
                            <Truck size={11} /> Fleet
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      <TransactionValidationModal
        isOpen={isContractModalOpen}
        onClose={() => setIsContractModalOpen(false)}
        dealData={contractModalDeal}
      />
    </div>
  );
}
