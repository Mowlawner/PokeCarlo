"""The stage (a)/(b) policy network (pikapro venv).

Input: the `richer` observation (rich block + extras) with its identity tokens (species, item, ability, four moves for each of the 12 rows) read through embedding
tables, plus a short memory: compact summaries of the player's previous two decisions and its previous action.
  body   : [obs without the id columns | row embeddings | memory] -> Linear -> tanh -> Linear -> tanh
  opp    : two heads of 47 logits = the opponent's per-slot action this turn (aux training target; labels are never inputs)
  policy : Linear([h | softmax(opp heads)]) over the 2,569 joint choices, masked.   value: Linear([h | softmax(opp heads)])
The predicted opponent distribution is an input of the policy (its own prediction, not the real choice).
Identity hiding (training only): with probability `hide_row` a row's identity tokens are all zeroed, otherwise each token is zeroed with probability `hide_tok`,
so the net cannot lean on memorised team identity: the numbers that describe the Pokemon (stats, damage, descriptors) stay."""
import torch, torch.nn as nn, torch.nn.functional as F

ID_START, ID_N = 6819, 84
MEM_ROWS, MEM_PER_ROW = 12, 17
MEM = MEM_ROWS * MEM_PER_ROW
SLOT = 47
ACTIONS = 2569
N_SPECIES, N_ITEM, N_ABILITY, N_MOVE = 2304, 2304, 1024, 1536


def prev_action_onehot(prev_act):
    """prev_act [B, 2] int (47-space, -1 none) -> [B, 94]."""
    p = prev_act.long(); out = torch.zeros(p.shape[0], 2 * SLOT, device=p.device)
    for k in (0, 1):
        ok = p[:, k] >= 0
        out[ok, k * SLOT + p[ok, k]] = 1.0
    return out


RES_N = 14


class Net2(nn.Module):
    def __init__(self, obs_size, hidden=768, hide_row=0.25, hide_tok=0.10, dropout=0.2, use_sheet=False, use_res=False, use_vmlp=False):
        super().__init__()
        self.use_sheet = use_sheet; self.use_res = use_res; self.use_vmlp = use_vmlp
        self.obs_size, self.hidden, self.hide_row, self.hide_tok = obs_size, hidden, hide_row, hide_tok
        self.e_sp, self.e_it, self.e_ab, self.e_mv = nn.Embedding(N_SPECIES, 24, padding_idx=0), nn.Embedding(N_ITEM, 12, padding_idx=0), nn.Embedding(N_ABILITY, 12, padding_idx=0), nn.Embedding(N_MOVE, 12, padding_idx=0)
        row_dim = 24 + 12 + 12 + 12
        inp = obs_size + 12 * row_dim + 2 * MEM + 2 * SLOT + (6 * row_dim + 1 if use_sheet else 0) + (RES_N if use_res else 0)
        self.body = nn.Sequential(nn.Dropout(dropout / 2), nn.Linear(inp, hidden), nn.Tanh(), nn.Dropout(dropout), nn.Linear(hidden, hidden), nn.Tanh(), nn.Dropout(dropout))
        self.opp = nn.Linear(hidden, 2 * SLOT)
        self.pi = nn.Linear(hidden + 2 * SLOT, ACTIONS)
        self.v = nn.Linear(hidden + 2 * SLOT, 1)
        if use_vmlp: self.vmlp = nn.Sequential(nn.Linear(hidden + 2 * SLOT, 256), nn.Tanh(), nn.Linear(256, 1))     # stage (b): a separate value head, trained first with the policy frozen

    @staticmethod
    def split_obs(obs):
        """A full `richer` observation (ids inside, as floats) -> (obs with the id columns zeroed, ids long [B, 84])."""
        ids = obs[:, ID_START:ID_START + ID_N].round().long().clamp_min(0)
        x = obs.clone(); x[:, ID_START:ID_START + ID_N] = 0
        return x, ids

    def embed_rows(self, ids):
        """ids [B, R, 7] long -> [B, R * 60] (species 24, item 12, ability 12, mean of the four moves 12)."""
        B = ids.shape[0]
        sp = self.e_sp(ids[..., 0].clamp(max=N_SPECIES - 1)); it = self.e_it(ids[..., 1].clamp(max=N_ITEM - 1)); ab = self.e_ab(ids[..., 2].clamp(max=N_ABILITY - 1))
        mvi = ids[..., 3:7].clamp(max=N_MOVE - 1); mv = self.e_mv(mvi); w = (mvi > 0).float().unsqueeze(-1); mv = (mv * w).sum(2) / w.sum(2).clamp_min(1.0)
        return torch.cat([sp, it, ab, mv], -1).reshape(B, -1)

    def forward(self, x, ids, mem, prev_act, mask, with_opp=False, sheet=None, sheet_known=None, res=None):
        """x [B, OBS] (ids zeroed), ids [B, 84] long, mem [B, 2*MEM], prev_act [B, 2] -> (dist, value[, opp logits [B, 2, 47]])."""
        B = x.shape[0]; ids = ids.view(B, 12, 7)
        if self.training and (self.hide_row > 0 or self.hide_tok > 0):
            keep = (torch.rand(B, 12, 1, device=x.device) >= self.hide_row) & (torch.rand(B, 12, 7, device=x.device) >= self.hide_tok)
            ids = ids * keep.long()
        rows = self.embed_rows(ids)
        parts = [x, rows, mem, prev_action_onehot(prev_act)]
        if self.use_sheet:      # the foe's open team sheet: 6 rows of ids and a flag for whether it is known (hidden = zeros and flag 0, as in play without a sheet)
            if sheet is None: sheet = torch.zeros(B, 6, 7, dtype=torch.long, device=x.device); sheet_known = torch.zeros(B, device=x.device)
            k = sheet_known.float().view(B, 1); parts += [self.embed_rows(sheet.long().view(B, 6, 7)) * k, k]
        if self.use_res:        # what happened to the player's own moves since its last decision (missed / failed / immune / blocked / stopped / hit), 2 slots x 7 flags
            parts.append(torch.zeros(B, RES_N, device=x.device) if res is None else res.float().view(B, RES_N))
        h = self.body(torch.cat(parts, -1))
        ol = self.opp(h).view(B, 2, SLOT)
        po = torch.cat([F.softmax(ol[:, 0], -1), F.softmax(ol[:, 1], -1)], -1)
        hp = torch.cat([h, po], -1)
        logits = self.pi(hp).masked_fill(~mask, -1e9)
        dist = torch.distributions.Categorical(logits=logits); value = (self.vmlp(hp) if self.use_vmlp else self.v(hp)).squeeze(-1)
        return (dist, value, ol) if with_opp else (dist, value)


def load_net2(path, dev="cpu"):
    ck = torch.load(path, map_location=dev, weights_only=False)
    a = ck.get("args", {}); net = Net2(ck["obs_size"], a.get("hidden", 768), dropout=0.0, use_sheet=a.get("sheet", False), use_res=a.get("res", False), use_vmlp=a.get("vmlp", False)).to(dev); net.load_state_dict(ck["model"]); net.eval(); return net
