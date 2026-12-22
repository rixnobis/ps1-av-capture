// Negotiated-congestion grid router (PathFinder) for the hat, called by route_hat.py.
//
// Layers: 0 = F.Cu, 1 = In2 (power strips only), 2 = B.Cu. In1 is solid GND and never routed.
// Every net is ripped up and rerouted against the others until no two nets want the same copper, then
// each net is rerouted once more with everything else fixed, which takes out the detours the
// negotiation left behind. 45 degree geometry only, a cost per bend, no turn sharper than 45 degrees,
// one width per net and layer. Deterministic: same input, same board.
//
// A B.Cu track and an In2 power strip exclude each other like two tracks of one layer (review note 3:
// no B.Cu track over an In2 split), and the analog video nets carry a halo that costs others to enter.
//
// usage: pf_route problem.txt result.txt [iterations]
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <queue>
#include <sstream>
#include <string>
#include <vector>
using namespace std;

static double G, OX, OY, CLR;
static int W, H, N;
static const int NL = 3;
struct Pt { double x, y; };
struct Shape { int net, lmask; double extra; bool hole; vector<Pt> p; };   // polygon; extra = added clearance
struct Term { vector<array<int, 3>> cells; vector<int> mask; };            // {layer, ix, iy}, outgoing copper directions
struct Net {
    string name; int id, code; int kind;     // kind 0 signal, 1 power, 2 pad to plane via
    double w[NL]; int cls[NL]; double lc[NL], vc; int halo; bool aggr;
    vector<Term> t;
    // result
    vector<vector<array<int, 3>>> paths;     // each: list of {layer, ix, iy}
    vector<pair<int, int>> stamps;           // (map index, cell)
    vector<pair<int, int>> nearst;
    bool ok = false; int conf = 0;
};
static vector<double> CW;                    // class widths; class index -> width. Class 0 is the via.
static const double VIA_D = 0.45;
static vector<vector<int16_t>> own;          // [layer*C + cls] static owner: 0 free, >0 net code, -1 blocked
static vector<vector<uint8_t>> occ;          // dynamic use by routed nets
static vector<vector<float>> hist;           // per layer
static vector<vector<uint8_t>> nearA, nearN; // halos: analog nets, aggressors
static vector<int16_t> viaBan;               // cells where no via may sit (SMD pads of any net), 1 = banned
static int C;
static const int DX[8] = {1, 1, 0, -1, -1, -1, 0, 1}, DY[8] = {0, 1, 1, 1, 0, -1, -1, -1};
static inline int cellOf(int x, int y) { return y * W + x; }
static inline int mi(int L, int c) { return L * C + c; }

static double segd(double px, double py, const Pt &a, const Pt &b) {
    double dx = b.x - a.x, dy = b.y - a.y, l = dx * dx + dy * dy;
    double t = l > 0 ? max(0.0, min(1.0, ((px - a.x) * dx + (py - a.y) * dy) / l)) : 0;
    return hypot(px - a.x - t * dx, py - a.y - t * dy);
}
static double polyd(double x, double y, const vector<Pt> &p) {
    if (p.size() == 1) return hypot(x - p[0].x, y - p[0].y);
    bool in = false; double d = 1e9;
    for (size_t i = 0, j = p.size() - 1; i < p.size(); j = i++) {
        d = min(d, segd(x, y, p[j], p[i]));
        if ((p[i].y > y) != (p[j].y > y) && x < (p[j].x - p[i].x) * (y - p[i].y) / (p[j].y - p[i].y) + p[i].x) in = !in;
    }
    return in && p.size() > 2 ? 0 : d;
}
static double halfw(int c) { return c == 0 ? VIA_D / 2 : CW[c] / 2; }

static vector<vector<pair<int, int>>> discCache; static vector<double> discR;
static const vector<pair<int, int>> &disc(double r) {
    for (size_t i = 0; i < discR.size(); i++) if (fabs(discR[i] - r) < 1e-9) return discCache[i];
    vector<pair<int, int>> v; int k = int(r / G) + 1;
    for (int y = -k; y <= k; y++) for (int x = -k; x <= k; x++) if (hypot(x, y) * G < r - 1e-6) v.push_back({x, y});
    discR.push_back(r); discCache.push_back(v);
    if (discCache.capacity() < 256) { discCache.reserve(256); }
    return discCache.back();
}

static vector<uint32_t> seen; static uint32_t seenE = 0;
static void stampPath(Net &n) {
    n.stamps.clear(); n.nearst.clear();
    if (n.paths.empty()) return;
    // discs of every path cell into every class map it excludes; each map cell counts once per net
    struct Item { int L; bool via; int x, y; };
    vector<Item> it;
    for (auto &p : n.paths) for (size_t i = 0; i < p.size(); i++) {
        it.push_back({p[i][0], false, p[i][1], p[i][2]});
        if (i && p[i][0] != p[i - 1][0]) it.push_back({0, true, p[i][1], p[i][2]});
        if (n.kind == 2 && i + 1 == p.size()) it.push_back({0, true, p[i][1], p[i][2]});
    }
    for (int L = 0; L < NL; L++) for (int c = 0; c < C; c++) {
        if (own[mi(L, c)].empty()) continue;
        ++seenE;
        for (auto &a : it) {
            double r;
            if (a.via) r = VIA_D / 2 + CLR + halfw(c);
            else if (a.L == L) r = n.w[L] / 2 + CLR + halfw(c);
            else if (c != 0 && ((a.L == 1 && L == 2) || (a.L == 2 && L == 1))) r = n.w[a.L] / 2 + CLR + 0.05 + halfw(c);
            else continue;
            for (auto &d : disc(r)) {
                int x = a.x + d.first, y = a.y + d.second;
                if (x < 0 || y < 0 || x >= W || y >= H) continue;
                int q = cellOf(x, y);
                if (seen[q] == seenE) continue;
                seen[q] = seenE;
                n.stamps.push_back({mi(L, c), q});
            }
        }
    }
    if (n.halo || n.aggr) for (int L = 0; L < NL; L += 2) {
        ++seenE;
        for (auto &a : it) if (a.via || a.L == L) for (auto &d : disc(1.6)) {
            int x = a.x + d.first, y = a.y + d.second;
            if (x < 0 || y < 0 || x >= W || y >= H) continue;
            int q = cellOf(x, y);
            if (seen[q] == seenE) continue;
            seen[q] = seenE;
            n.nearst.push_back({L, q});
        }
    }
    for (auto &s : n.stamps) occ[s.first][s.second]++;
    for (auto &s : n.nearst) (n.halo ? nearA : nearN)[s.first][s.second]++;
}
static void rip(Net &n) {
    for (auto &s : n.stamps) occ[s.first][s.second]--;
    for (auto &s : n.nearst) (n.halo ? nearA : nearN)[s.first][s.second]--;
    n.stamps.clear(); n.nearst.clear(); n.paths.clear(); n.ok = false;
}

// search state = (layer, cell, dir 0-7 or 8 none)
struct State { float g; uint32_t e; int32_t p; };
static vector<State> S; static uint32_t gE = 0;
static double HW = 1.0;          // heuristic weight: above 1 while negotiating (faster), 1 for the final pass (exact)
static inline size_t sid(int L, int q, int d) { return (size_t(q) * NL + L) * 9 + d; }
static double pres; static bool hard;
static double BEND = 0.35;

static inline bool stat_ok(const Net &n, int L, int c, int q) { int o = own[mi(L, c)][q]; return o == 0 || o == n.code; }

static bool viaOK(const Net &n, int x, int y, const vector<pair<int, int>> &ownVias, double &pc) {
    int q = cellOf(x, y);
    if (viaBan[q]) return false;
    pc = 0;
    for (int L = 0; L < NL; L++) {
        if (!stat_ok(n, L, 0, q)) return false;
        int o = occ[mi(L, 0)][q];
        if (o) { if (hard) return false; pc += o; }
    }
    for (auto &v : ownVias) { double d = hypot(v.first - x, v.second - y) * G; if (d > 1e-6 && d < 0.6 + 1e-6) return false; }
    return true;
}

static long gexp = 0;
static bool routeNet(Net &n) {
    vector<uint8_t> done(n.t.size(), 0);
    struct Src { int L, x, y, mask; bool anyvia; };
    vector<Src> tree;
    vector<pair<int, int>> ownVias;
    static vector<uint8_t> treeMask; if (treeMask.empty()) treeMask.assign(size_t(N) * NL, 0);
    static vector<uint8_t> inTree; if (inTree.empty()) inTree.assign(size_t(N) * NL, 0);
    vector<size_t> touched;
    auto addTree = [&](int L, int x, int y, int mask, bool any) {
        size_t k = size_t(cellOf(x, y)) * NL + L;
        if (!inTree[k]) { inTree[k] = 1; touched.push_back(k); tree.push_back({L, x, y, 0, any}); }
        treeMask[k] |= mask;
    };
    auto addTerm = [&](size_t i) { done[i] = 1; for (size_t j = 0; j < n.t[i].cells.size(); j++) { auto &c = n.t[i].cells[j]; addTree(c[0], c[1], c[2], n.t[i].mask[j], true); } };
    addTerm(0);
    bool all = true;
    size_t left = n.t.size() - 1;
    if (n.kind == 2) left = 1;
    while (left) {
        // nearest unreached terminal to the tree
        int tgt = -1; double bd = 1e18;
        if (n.kind != 2) for (size_t i = 0; i < n.t.size(); i++) if (!done[i]) for (auto &c : n.t[i].cells) for (size_t k = 0; k < tree.size(); k += 1 + tree.size() / 400) {
            double d = hypot(c[1] - tree[k].x, c[2] - tree[k].y);
            if (d < bd) { bd = d; tgt = int(i); }
        }
        ++gE;
        typedef pair<float, uint32_t> QE;
        static vector<QE> store; store.clear();
        priority_queue<QE, vector<QE>, greater<QE>> pq(greater<QE>(), move(store));
        double lcmin = min(n.lc[0], min(n.lc[1], n.lc[2]));
        auto heur = [&](int x, int y) -> double {
            if (n.kind == 2) return 0;
            double b = 1e18;
            for (auto &c : n.t[tgt].cells) { double dx = abs(c[1] - x), dy = abs(c[2] - y); b = min(b, max(dx, dy) + 0.41421 * min(dx, dy)); }
            return b * G * lcmin * HW;
        };
        static vector<uint8_t> isT; if (isT.empty()) isT.assign(size_t(N) * NL, 0);
        vector<size_t> tset;
        if (n.kind != 2) for (size_t j = 0; j < n.t[tgt].cells.size(); j++) { auto &c = n.t[tgt].cells[j]; size_t k = size_t(cellOf(c[1], c[2])) * NL + c[0]; isT[k] = 1; treeMask[k] |= 0; tset.push_back(k); }
        for (auto &s : tree) { if (n.cls[s.L] < 0 || !stat_ok(n, s.L, n.cls[s.L], cellOf(s.x, s.y))) continue; size_t k = sid(s.L, cellOf(s.x, s.y), 8); S[k].g = 0; S[k].e = gE; S[k].p = -1; pq.push({float(heur(s.x, s.y)), uint32_t(k)}); }
        // vias of this net already in the tree let it leave on any routable layer
        size_t found = SIZE_MAX; long exp = 0;
        while (!pq.empty()) {
            auto [f, k0] = pq.top(); pq.pop();
            size_t k = k0; int d = k % 9; size_t ck = k / 9; int L = ck % NL; int q = int(ck / NL); int x = q % W, y = q / W;
            double g = S[k].g;
            if (f > g + heur(x, y) + 1e-3) continue;
            if (++exp > 60000000) break;
            gexp++;
            if (n.kind != 2 && isT[ck]) {
                bool okm = true;
                if (d < 8) for (size_t j = 0; j < n.t[tgt].cells.size(); j++) { auto &c = n.t[tgt].cells[j]; if (c[0] == L && c[1] == x && c[2] == y) { int back = (d + 4) & 7, m = n.t[tgt].mask[j]; if (m & ((1 << back) | (1 << ((back + 1) & 7)) | (1 << ((back + 7) & 7)))) okm = false; } }
                if (okm) { found = k; break; }
            }
            if (n.kind == 2 && L == 0) {
                double pc; if (viaOK(n, x, y, ownVias, pc) && (hard || true)) {
                    double extra = hard ? 0 : pc * pres + hist[0][q] * (pc > 0 ? 1 : 0.2);
                    if (extra == 0) { found = k; break; }
                    // a contested via site: a virtual goal at its price
                    size_t kk = sid(1, q, 8); double ng = g + extra;
                    if (S[kk].e != gE || ng < S[kk].g - 1e-9) { S[kk].g = ng; S[kk].e = gE; S[kk].p = int32_t(k); pq.push({float(ng), uint32_t(kk)}); }
                }
            }
            if (n.kind == 2 && L == 1) { found = S[k].p; break; }
            int tm = (d == 8 && inTree[ck]) ? treeMask[ck] : 0;
            for (int nd = 0; nd < 8; nd++) {
                double bc = 0;
                if (d < 8) { int t = abs(nd - d); t = min(t, 8 - t); if (t > 1) continue; bc = t ? BEND : 0; }
                else if (tm & ((1 << nd) | (1 << ((nd + 1) & 7)) | (1 << ((nd + 7) & 7)))) continue;
                int nx = x + DX[nd], ny = y + DY[nd];
                if (nx < 0 || ny < 0 || nx >= W || ny >= H) continue;
                int nq = cellOf(nx, ny); int c = n.cls[L];
                if (c < 0 || !stat_ok(n, L, c, nq)) continue;
                int o = occ[mi(L, c)][nq];
                if (o && hard) continue;
                double len = (nd & 1 ? 1.41421 : 1.0) * G;
                double cost = len * n.lc[L];
                if (!hard) cost *= (1 + hist[L][nq]) * (1 + pres * o);
                if (L != 1) {
                    if (n.halo) cost += len * (2.5 * nearN[L][nq] + 2.5 * nearA[L][nq]);
                    else if (n.kind == 0) cost += len * 2.5 * nearA[L][nq];
                }
                size_t nk = sid(L, nq, nd); double ng = g + cost + bc;
                if (S[nk].e != gE || ng < S[nk].g - 1e-7) { S[nk].g = ng; S[nk].e = gE; S[nk].p = int32_t(k); pq.push({float(ng + heur(nx, ny)), uint32_t(nk)}); }
            }
            if (n.kind != 2) {
                double pc = 0; bool ex = false;
                for (auto &v : ownVias) if (v.first == x && v.second == y) ex = true;
                if (ex || viaOK(n, x, y, ownVias, pc)) for (int L2 = 0; L2 < NL; L2++) {
                    if (L2 == L || n.cls[L2] < 0 || !stat_ok(n, L2, n.cls[L2], q)) continue;
                    size_t nk = sid(L2, q, 8); double ng = g + (ex ? 0.05 : n.vc * (1 + pres * pc) * (1 + hist[0][q]));
                    if (S[nk].e != gE || ng < S[nk].g - 1e-7) { S[nk].g = ng; S[nk].e = gE; S[nk].p = int32_t(k); pq.push({float(ng + heur(x, y)), uint32_t(nk)}); }
                }
            }
        }
        for (auto k : tset) isT[k] = 0;
        if (found == SIZE_MAX) { all = false; if (n.kind == 2) break; done[tgt] = 1; left--; continue; }
        vector<array<int, 3>> path;
        for (int64_t k = int64_t(found); k != -1; k = S[k].p) { size_t ck = size_t(k) / 9; int q = int(ck / NL); path.push_back({int(ck % NL), q % W, q / W}); }
        reverse(path.begin(), path.end());
        for (size_t i = 0; i < path.size(); i++) {
            int m = 0;
            auto dirto = [&](size_t j) { int dx = path[j][1] - path[i][1], dy = path[j][2] - path[i][2]; if (path[j][0] != path[i][0]) return 0; for (int d = 0; d < 8; d++) if (DX[d] == dx && DY[d] == dy) return 1 << d; return 0; };
            if (i) m |= dirto(i - 1);
            if (i + 1 < path.size()) m |= dirto(i + 1);
            addTree(path[i][0], path[i][1], path[i][2], m, false);
            if (i && path[i][0] != path[i - 1][0]) { pair<int, int> v{path[i][1], path[i][2]}; if (find(ownVias.begin(), ownVias.end(), v) == ownVias.end()) ownVias.push_back(v); }
        }
        n.paths.push_back(path);
        if (n.kind != 2) addTerm(tgt);
        left--;
    }
    for (auto k : touched) { inTree[k] = 0; treeMask[k] = 0; }
    n.ok = all;
    return all;
}

static int conflicts(const Net &n) {      // path cells another net also wants (own stamps are in place: count > 1)
    int k = 0;
    for (auto &p : n.paths) for (size_t i = 0; i < p.size(); i++) {
        int q = cellOf(p[i][1], p[i][2]);
        if (occ[mi(p[i][0], n.cls[p[i][0]])][q] > 1) k++;
        if ((i && p[i][0] != p[i - 1][0]) || (n.kind == 2 && i + 1 == p.size())) for (int L = 0; L < NL; L++) if (occ[mi(L, 0)][q] > 1) k++;
    }
    return k;
}

int main(int argc, char **argv) {
    auto t0 = chrono::steady_clock::now();
    auto el = [&] { return chrono::duration<double>(chrono::steady_clock::now() - t0).count(); };
    ifstream f(argv[1]); string line, w;
    bool verbose = getenv("PF_VERBOSE");
    int iters = argc > 3 ? atoi(argv[3]) : 60;
    vector<Shape> shapes; vector<Net> nets; vector<Pt> outline; double edge = 0.4;
    CW.push_back(VIA_D);
    auto cls = [&](double ww) { for (size_t i = 1; i < CW.size(); i++) if (fabs(CW[i] - ww) < 1e-6) return int(i); CW.push_back(ww); return int(CW.size() - 1); };
    while (getline(f, line)) {
        istringstream s(line); if (!(s >> w)) continue;
        if (w == "grid") s >> G >> OX >> OY >> W >> H >> CLR >> edge;
        else if (w == "outline") { double x, y; while (s >> x >> y) outline.push_back({x, y}); }
        else if (w == "shape") { Shape p; s >> p.net >> p.lmask >> p.extra >> p.hole; double x, y; while (s >> x >> y) p.p.push_back({x, y}); shapes.push_back(p); }
        else if (w == "net") {
            Net n; s >> n.name >> n.code >> n.kind; for (int L = 0; L < NL; L++) { s >> n.w[L] >> n.lc[L]; n.cls[L] = n.w[L] > 0 ? cls(n.w[L]) : -1; if (n.cls[L] < 0) n.lc[L] = 1e9; }
            s >> n.vc >> n.halo >> n.aggr; nets.push_back(n);
        } else if (w == "term") { Term t; int L, m; double x, y; while (s >> L >> x >> y >> m) { t.cells.push_back({L, int(lround((x - OX) / G)), int(lround((y - OY) / G))}); t.mask.push_back(m); } nets.back().t.push_back(t); }
    }
    C = int(CW.size()); N = W * H;
    own.resize(NL * C); occ.resize(NL * C); seen.assign(N, 0); viaBan.assign(N, 0);
    hist.assign(NL, vector<float>(N, 0)); nearA.assign(NL, vector<uint8_t>(N, 0)); nearN = nearA;
    discCache.reserve(256);
    vector<uint8_t> need(NL * C, 0);
    for (auto &n : nets) for (int L = 0; L < NL; L++) if (n.cls[L] >= 0) need[mi(L, n.cls[L])] = 1;
    for (int L = 0; L < NL; L++) need[mi(L, 0)] = 1;
    for (int m = 0; m < NL * C; m++) if (need[m]) { own[m].assign(N, 0); occ[m].assign(N, 0); }
    // board edge
    for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) {
        double px = OX + x * G, py = OY + y * G, d = 1e9; bool in = false;
        for (size_t i = 0, j = outline.size() - 1; i < outline.size(); j = i++) {
            d = min(d, segd(px, py, outline[j], outline[i]));
            if ((outline[i].y > py) != (outline[j].y > py) && px < (outline[j].x - outline[i].x) * (py - outline[i].y) / (outline[j].y - outline[i].y) + outline[i].x) in = !in;
        }
        if (in && d > edge + 0.6) continue;
        for (int m = 0; m < NL * C; m++) if (need[m] && (!in || d < edge + halfw(m % C) + 0.01)) own[m][cellOf(x, y)] = -1;
    }
    for (auto &p : shapes) {
        double x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
        for (auto &q : p.p) { x0 = min(x0, q.x); x1 = max(x1, q.x); y0 = min(y0, q.y); y1 = max(y1, q.y); }
        double R = CLR + max(0.0, p.extra) + 0.6;
        for (int y = max(0, int((y0 - R - OY) / G)); y <= min(H - 1, int((y1 + R - OY) / G) + 1); y++)
            for (int x = max(0, int((x0 - R - OX) / G)); x <= min(W - 1, int((x1 + R - OX) / G) + 1); x++) {
                double d = polyd(OX + x * G, OY + y * G, p.p); int q = cellOf(x, y);
                if (p.extra < 0) {                              // fine-pitch pad seen by its own net: enter at the stub tip only
                    for (int c = 1; c < C; c++) if (need[mi(0, c)] && d < halfw(c) - 1e-6 && own[mi(0, c)][q] >= 0) own[mi(0, c)][q] = -1;
                    continue;
                }
                if (d < VIA_D / 2 + 0.06) viaBan[q] = 1;       // no via in or against a pad, own net included
                for (int L = 0; L < NL; L++) if (p.lmask >> L & 1) for (int c = 0; c < C; c++) {
                    int m = mi(L, c); if (!need[m]) continue;
                    if (d < CLR + p.extra + halfw(c) + 0.004) { int16_t &o = own[m][q]; if (p.net <= 0) o = -1; else if (o == 0) o = int16_t(p.net); else if (o != p.net) o = -1; }
                }
            }
    }
    // a terminal inside foreign copper's clearance can never be left: that is a placement fault, so name it
    int blocked = 0;
    for (auto &n : nets) for (auto &t : n.t) { bool ok = false; for (auto &c : t.cells) if (n.cls[c[0]] >= 0 && stat_ok(n, c[0], n.cls[c[0]], cellOf(c[1], c[2]))) ok = true;
        if (!ok) { blocked++; printf("pf: BLOCKED terminal of %s at %.2f %.2f\n", n.name.c_str(), OX + t.cells[0][1] * G, OY + t.cells[0][2] * G); } }
    if (blocked) { printf("pf: %d blocked terminals, fix the placement\n", blocked); return 4; }
    S.assign(size_t(N) * NL * 9, State{0, 0, -1});
    printf("pf: %d x %d cells, %d classes, %zu nets, %zu shapes, setup %.1f s\n", W, H, C, nets.size(), shapes.size(), el()); fflush(stdout);
    // order: power trees, then short nets first
    vector<int> order(nets.size()); for (size_t i = 0; i < nets.size(); i++) order[i] = int(i);
    auto span = [&](const Net &n) { double x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9; for (auto &t : n.t) for (auto &c : t.cells) { x0 = min(x0, double(c[1])); x1 = max(x1, double(c[1])); y0 = min(y0, double(c[2])); y1 = max(y1, double(c[2])); } return x1 - x0 + y1 - y0; };
    stable_sort(order.begin(), order.end(), [&](int a, int b) { int ka = nets[a].kind == 0, kb = nets[b].kind == 0; return ka != kb ? ka < kb : span(nets[a]) < span(nets[b]); });
    pres = 0.5; hard = false; HW = 1.4; int bestc = 1 << 30, stall = 0;
    for (int it = 0; it < iters; it++) {
        int nc = 0, un = 0, rer = 0; long cells = 0;
        for (int i : order) {
            Net &n = nets[i];
            if (it && n.ok && conflicts(n) == 0) continue;
            double t1 = el(); gexp = 0; rip(n); routeNet(n); double t2 = el(); stampPath(n); rer++;
            if (verbose && (!n.ok || t2 - t1 > (atof(getenv("PF_VERBOSE"))))) { printf("pf:   %s%s %ld expansions %.1f s, stamp %.1f s, at %.1f\n", n.name.c_str(), n.ok ? "" : " FAILED", gexp, t2 - t1, el() - t2, el()); fflush(stdout); }
        }
        for (auto &n : nets) { n.conf = conflicts(n); cells += n.conf; nc += n.conf > 0; un += !n.ok; }
        for (auto &n : nets) if (n.conf) for (auto &p : n.paths) for (auto &c : p) { int q = cellOf(c[1], c[2]); if (occ[mi(c[0], n.cls[c[0]])][q] > 1) hist[c[0]][q] += 0.6f; if (occ[mi(0, 0)][q] > 1) hist[0][q] += 0.1f; }
        printf("pf: iteration %d rerouted %d, conflicting nets %d (%ld cells), unrouted %d, %.1f s\n", it, rer, nc, cells, un, el());
        if (nc + un <= 14) { for (auto &n : nets) if (n.conf || !n.ok) { printf("pf:     %s%s", n.name.c_str(), n.ok ? "" : " UNROUTED");
            for (auto &p : n.paths) for (auto &c : p) if (occ[mi(c[0], n.cls[c[0]])][cellOf(c[1], c[2])] > 1) { printf(" L%d(%.2f,%.2f)", c[0], OX + c[1] * G, OY + c[2] * G); break; } printf("\n"); } }
        fflush(stdout);
        pres = min(pres * 1.35, 60.0);
        stall = nc < bestc ? 0 : stall + 1;
        bestc = min(bestc, nc);
        if (!nc || (stall >= 12 && nc < 10)) break;
    }
    // hand back a legal board whatever happened: drop the worst conflicting net until none is left
    vector<string> dropped;
    while (true) { Net *b = nullptr; for (auto &n : nets) { n.conf = conflicts(n); if (n.conf && (!b || n.conf > b->conf)) b = &n; } if (!b) break; dropped.push_back(b->name); rip(*b); }
    hard = true; pres = 0; HW = 1.1;
    for (int pass = 0; pass < 2; pass++) for (int i : order) {        // straightening: every net against a fixed rest
        Net &n = nets[i]; bool was = n.ok; auto keep = n.paths; rip(n);
        if (!routeNet(n) && was) { n.paths = keep; n.ok = true; }
        stampPath(n);
    }
    int un = 0; ofstream o(argv[2]);
    for (auto &n : nets) {
        if (!n.ok) { un++; printf("pf: UNROUTED %s (code %d, kind %d)\n", n.name.c_str(), n.code, n.kind); }
        for (auto &p : n.paths) {
            size_t i = 0;
            while (i + 1 < p.size()) {
                if (p[i][0] != p[i + 1][0]) { o << "via " << n.code << " " << OX + p[i][1] * G << " " << OY + p[i][2] * G << "\n"; i++; continue; }
                size_t j = i + 1; int dx = p[j][1] - p[i][1], dy = p[j][2] - p[i][2];
                while (j + 1 < p.size() && p[j + 1][0] == p[i][0] && p[j + 1][1] - p[j][1] == dx && p[j + 1][2] - p[j][2] == dy) j++;
                o << "seg " << n.code << " " << p[i][0] << " " << n.w[p[i][0]] << " " << OX + p[i][1] * G << " " << OY + p[i][2] * G << " " << OX + p[j][1] * G << " " << OY + p[j][2] * G << "\n";
                i = j;
            }
            if (n.kind == 2 && !p.empty()) o << "via " << n.code << " " << OX + p.back()[1] * G << " " << OY + p.back()[2] * G << "\n";
        }
    }
    printf("pf: done, unrouted %d, %.1f s\n", un, el());
    return un ? 3 : 0;
}
