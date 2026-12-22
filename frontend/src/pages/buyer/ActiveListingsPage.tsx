import { useState, useMemo } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { Plus, Edit2, Trash2, ClipboardList, Search } from 'lucide-react';
import { useAuth } from '@/contexts/AuthContext';
import { api } from '@/services/api';
import PostRequirementModal from '@/components/forms/PostRequirementModal';
import StartNegotiationModal, { StartNegotiationConfirmPayload } from '@/components/modals/StartNegotiationModal';
import { CANONICAL_CROPS } from '@/constants/crops';

const matchCrops = (a: string | undefined | null, b: string | undefined | null) => {
  if (!a || !b) return false;
  return a.trim().toLowerCase() === b.trim().toLowerCase();
};

export default function ActiveListingsPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [listingsSearch, setListingsSearch] = useState('');
  const [listingsFilterCrop, setListingsFilterCrop] = useState('');
  const [selectedCrop, setSelectedCrop] = useState('Soybean');
  const [isPostReqModalOpen, setIsPostReqModalOpen] = useState(false);
  const [configListing, setConfigListing] = useState<any | null>(null);
  const [isStartingNeg, setIsStartingNeg] = useState(false);

  const { data: requirementsData = [], isLoading } = useQuery({
    queryKey: ['buyer-requirements'],
    queryFn: async () => {
      const res = await api.get('/requirements');
      const raw = res.data?.data ?? res.data?.requirements ?? res.data ?? [];
      return Array.isArray(raw) ? raw : [];
    },
    staleTime: 10000,
  });

  const { data: negotiationsData = [] } = useQuery({
    queryKey: ['buyer-negotiations'],
    queryFn: async () => {
      const res = await api.get('/negotiations');
      const raw = res.data?.data ?? res.data?.negotiations ?? res.data ?? [];
      return Array.isArray(raw) ? raw : [];
    },
    staleTime: 10000,
  });

  const filteredRequirements = useMemo(() => {
    return (requirementsData || []).filter((req: any) => {
      if (listingsFilterCrop && !matchCrops(req.crop, listingsFilterCrop)) return false;
      if (listingsSearch.trim()) {
        const q = listingsSearch.toLowerCase();
        const text = `${req.crop || ''} ${req.location || ''} ${req.quality_grade || ''} ${req.status || ''} ${req.strategy || ''}`.toLowerCase();
        if (!text.includes(q)) return false;
      }
      return true;
    });
  }, [requirementsData, listingsFilterCrop, listingsSearch]);

  const handleConfirmStartNegotiation = async (config: StartNegotiationConfirmPayload) => {
    if (!configListing || isStartingNeg) return;
    const req = configListing;
    try {
      setIsStartingNeg(true);
      const res = await api.post('/negotiations/start-negotiation', {
        requirement_id: req.id || req.requirement_id,
        crop: req.crop,
        quantity: Number(req.quantity || 1000),
        min_price: Number(req.target_price || req.min_price || 45),
        target_price: Number(req.target_price || req.min_price || 45),
        max_price: Number(req.max_price || req.maxBudget || req.target_price || 55),
        location: req.location || 'Maharashtra',
        selected_services: {
          farmer_matching: config.selected_services.farmer_matching === true,
          transport: config.selected_services.transport === true,
          warehouse: config.selected_services.warehouse === true,
          processor: config.selected_services.processor === true,
        },
        workflow_mode: config.workflow_mode,
        ...(config.self_arranged_produce ? { self_arranged_produce: config.self_arranged_produce } : {}),
        ...(config.self_arranged_transport ? { self_arranged_transport: config.self_arranged_transport } : {}),
      });
      const negId = res.data?.negotiation_id || res.data?.data?.negotiation_id;
      setConfigListing(null);
      queryClient.invalidateQueries({ queryKey: ['buyer-negotiations'] });
      if (negId) {
        navigate(`/negotiations/${negId}`, {
          state: {
            ...req,
            negotiation_id: negId,
            selected_services: config.selected_services,
            workflow_mode: config.workflow_mode,
          },
        });
      } else {
        navigate('/negotiations');
      }
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Could not start negotiation for this listing.');
    } finally {
      setIsStartingNeg(false);
    }
  };

  const handleDeleteRequirement = async (reqId: string, crop: string) => {
    if (!window.confirm(`Expire / delete procurement listing for ${crop}?`)) return;
    try {
      await api.delete(`/requirements/${reqId}`);
      queryClient.invalidateQueries({ queryKey: ['buyer-requirements'] });
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Failed to delete listing.');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-slate-900 flex items-center gap-2">
            <ClipboardList className="text-emerald-600" size={26} /> Active Listings
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Manage all procurement orders posted by {user?.name || 'your buyer account'}.
          </p>
        </div>
        <button
          id="new-listing-btn"
          onClick={() => setIsPostReqModalOpen(true)}
          className="inline-flex items-center gap-2 px-4 py-2.5 bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-bold rounded-xl shadow-sm transition cursor-pointer active:scale-95"
        >
          <Plus size={16} /> New Listing
        </button>
      </div>

      <div className="bg-white rounded-2xl shadow-sm border border-slate-100 overflow-hidden">
        <div className="p-5 border-b border-slate-100 flex flex-wrap gap-4 justify-between items-center">
          <div className="flex items-center gap-2">
            <h2 className="font-bold text-lg text-slate-800">Your Active Listings</h2>
            <span className="px-2 py-0.5 bg-emerald-50 text-emerald-700 text-xs font-semibold rounded-full border border-emerald-200">
              {filteredRequirements.length} Procurement {filteredRequirements.length === 1 ? 'Order' : 'Orders'}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="relative">
              <Search size={14} className="text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                placeholder="Search crop, district, status..."
                value={listingsSearch}
                onChange={(e) => setListingsSearch(e.target.value)}
                className="text-sm border border-slate-200 rounded-lg pl-8 pr-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-emerald-400"
              />
            </div>
            <select
              value={listingsFilterCrop}
              onChange={(e) => setListingsFilterCrop(e.target.value)}
              className="text-sm border border-slate-200 rounded-lg px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-emerald-400 font-medium"
            >
              <option value="">All 7 Crops</option>
              {CANONICAL_CROPS.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-slate-500">
              <tr>
                <th className="px-5 py-3 font-medium">Crop</th>
                <th className="px-5 py-3 font-medium">Volume</th>
                <th className="px-5 py-3 font-medium">Target / Max Price</th>
                <th className="px-5 py-3 font-medium">Destination</th>
                <th className="px-5 py-3 font-medium">Status</th>
                <th className="px-5 py-3 font-medium">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {isLoading ? (
                <tr>
                  <td colSpan={6} className="p-8 text-center text-slate-400">
                    Loading active procurement listings...
                  </td>
                </tr>
              ) : filteredRequirements.length === 0 ? (
                <tr>
                  <td colSpan={6} className="p-10 text-center text-slate-400">
                    <p className="font-semibold text-slate-600 mb-1">No active procurement listings found</p>
                    <p className="text-xs">Try adjusting your filters or click &quot;+ New Listing&quot; to post a requirement.</p>
                  </td>
                </tr>
              ) : (
                filteredRequirements.map((req: any) => {
                  const reqId = req.id || req.requirement_id || req._id;
                  const matchingNeg = (negotiationsData || []).find(
                    (n: any) =>
                      (n.requirement_id &&
                        (n.requirement_id === reqId ||
                          n.requirement_id === req.id ||
                          n.requirement_id === req.requirement_id)) ||
                      (matchCrops(n.crop, req.crop) &&
                        ['ACTIVE', 'IN_PROGRESS', 'ROUND_1', 'ROUND_2', 'ROUND_3', 'NEGOTIATING'].includes(n.status))
                  );
                  const isNegotiating = Boolean(matchingNeg);
                  const status = isNegotiating ? 'NEGOTIATING' : req.status || 'ACTIVE';
                  const targetP = req.target_price || req.min_price || req.maxBudget || 0;
                  const maxP = req.max_price || req.reservation_price || req.maxBudget;

                  return (
                    <tr key={reqId} className="hover:bg-slate-50/50 transition">
                      <td className="px-5 py-4 font-medium text-slate-800">
                        <div className="flex flex-col">
                          <span className="font-bold text-slate-900">{req.crop}</span>
                          <span className="text-[11px] text-slate-400">
                            {req.quality_grade || req.quality || req.strategy || 'Grade A'}
                          </span>
                        </div>
                      </td>
                      <td className="px-5 py-4 text-slate-600">
                        {Number(req.quantity || 0).toLocaleString()} kg
                      </td>
                      <td className="px-5 py-4 font-medium text-emerald-600">
                        ₹{targetP}/kg
                        {maxP ? <span className="text-slate-400 text-xs block">Max ₹{maxP}/kg</span> : null}
                      </td>
                      <td className="px-5 py-4 text-slate-600 text-xs">
                        {req.location || req.delivery_location || 'Maharashtra'}
                      </td>
                      <td className="px-5 py-4">
                        <span
                          className={`px-2.5 py-1 text-xs rounded-full font-bold inline-flex items-center gap-1 ${
                            status === 'ACTIVE'
                              ? 'bg-emerald-100 text-emerald-800'
                              : status === 'NEGOTIATING'
                              ? 'bg-blue-100 text-blue-700'
                              : status === 'DEAL'
                              ? 'bg-purple-100 text-purple-700'
                              : 'bg-slate-100 text-slate-600'
                          }`}
                        >
                          {status}
                        </span>
                      </td>
                      <td className="px-5 py-4">
                        <div className="flex items-center gap-2">
                          {status === 'NEGOTIATING' ? (
                            <button
                              onClick={() => {
                                const negId = matchingNeg?.negotiation_id || matchingNeg?.id;
                                navigate(negId ? `/negotiations/${negId}` : '/negotiations');
                              }}
                              className="text-emerald-600 font-bold hover:underline text-xs whitespace-nowrap cursor-pointer"
                            >
                              View Room
                            </button>
                          ) : (
                            <button
                              onClick={() => setConfigListing(req)}
                              disabled={isStartingNeg}
                              className="bg-blue-600 hover:bg-blue-700 text-white px-3 py-1.5 rounded-lg text-xs font-bold transition shadow-sm whitespace-nowrap cursor-pointer active:scale-95 disabled:opacity-50"
                            >
                              AI Match &amp; Negotiate
                            </button>
                          )}

                          <button
                            title="Edit Requirement"
                            onClick={() => {
                              setSelectedCrop(req.crop);
                              setIsPostReqModalOpen(true);
                            }}
                            className="p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-100 rounded-lg transition cursor-pointer"
                          >
                            <Edit2 size={14} />
                          </button>

                          <button
                            title="Expire / Delete Listing"
                            onClick={() => handleDeleteRequirement(reqId, req.crop)}
                            className="p-1.5 text-slate-400 hover:text-red-600 hover:bg-red-50 rounded-lg transition cursor-pointer"
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      <StartNegotiationModal
        isOpen={Boolean(configListing)}
        listing={configListing}
        isSubmitting={isStartingNeg}
        onClose={() => {
          if (!isStartingNeg) setConfigListing(null);
        }}
        onConfirm={handleConfirmStartNegotiation}
      />

      <PostRequirementModal
        isOpen={isPostReqModalOpen}
        onClose={() => setIsPostReqModalOpen(false)}
        initialCrop={selectedCrop}
        onSuccess={() => {
          setIsPostReqModalOpen(false);
          queryClient.invalidateQueries({ queryKey: ['buyer-requirements'] });
        }}
      />
    </div>
  );
}
