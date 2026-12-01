// Open-loop search tree and one ISMCTS iteration. A node stands for a public
// action sequence; the same code runs sequentially (PlainF64) or shared by a
// team (atomic policies). Rewards are stored from the searching player's view.
#pragma once
#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include <memory>
#include <type_traits>
#include <vector>

#include "stats/policies.hpp"
#include "util/counters.hpp"
#include "util/rng.hpp"

namespace pm {

constexpr int kActions = 3;

struct SearchConfig {
    double ucb_c = 0.25;          // exploration constant, in normalised-reward units
    double virtual_loss = 1.0;    // pessimistic reward charged while a visit is in flight
    uint32_t pool_nodes = 1u << 16;
    int playouts = 1;             // rollouts per expanded leaf; 1 in every main experiment
};

struct RootStats {
    uint64_t visits[kActions] = {0, 0, 0};
    double sum[kActions] = {0, 0, 0};
    Counters counters;
    double wall_s = 0;
    uint64_t iterations = 0;
    size_t bytes_per_node = 0;

    double mean(int a) const { return visits[a] ? sum[a] / static_cast<double>(visits[a]) : 0.0; }
    double value() const {
        double s = 0, n = 0;
        for (int a = 0; a < kActions; ++a) s += sum[a], n += static_cast<double>(visits[a]);
        return n > 0 ? s / n : 0.0;
    }
    int best() const {  // most visited; ties broken by the higher mean
        int b = -1;
        for (int a = 0; a < kActions; ++a) {
            if (!visits[a]) continue;
            if (b < 0 || visits[a] > visits[b] || (visits[a] == visits[b] && mean(a) > mean(b)))
                b = a;
        }
        return b;
    }
    void merge(const RootStats& o) {
        for (int a = 0; a < kActions; ++a) visits[a] += o.visits[a], sum[a] += o.sum[a];
        counters += o.counters;
        iterations += o.iterations;
        bytes_per_node = o.bytes_per_node;
    }
};

// PM_NODE_ALIGN=64 is a diagnostic build that gives every node its own cache line.
#ifndef PM_NODE_ALIGN
#define PM_NODE_ALIGN 8
#endif
template <class P>
constexpr int node_align() { return policy_align<P>::value > PM_NODE_ALIGN ? policy_align<P>::value : PM_NODE_ALIGN; }
template <class P, bool Fused = is_fused<P>::value>
struct alignas(node_align<P>()) NodeT {
    typename P::template Counter<uint64_t> visits;
    typename P::template Counter<uint32_t> child[kActions];  // pool index, 0 = absent
    [[no_unique_address]] typename P::Aux aux;
    typename P::Cell sum;
};
template <class P>
struct alignas(PM_NODE_ALIGN) NodeT<P, true> {
    std::atomic<uint64_t> word;  // visits and reward sum, see Pack64
    std::atomic<uint32_t> child[kActions];
};
template <class P>
using Node = NodeT<P>;

template <class G, class P>
class Tree {
public:
    using N = Node<P>;
    static constexpr uint32_t kRoot = 1;
    static constexpr uint32_t kBlock = 64;  // nodes handed to a thread at a time

    explicit Tree(const SearchConfig& cfg)
        : cfg_(cfg), pool_(static_cast<N*>(zeroed(cfg.pool_nodes * sizeof(N)))),
          scale_(G::kMaxPot * cfg.playouts),
          bias_(std::llrint(std::max(cfg.virtual_loss, 0.5) * G::kMaxPot * cfg.playouts)) {
        if (!pool_) std::abort();
        if (kFused && std::fabs(std::max(cfg.virtual_loss, 0.5) * scale_ - bias_) > 1e-9) {
            std::fprintf(stderr, "PACK64 needs an integer virtual loss in reward units\n");
            std::abort();
        }
        reset();
    }
    void reset() {
        // Children of fresh nodes are set at allocation, so only the root needs it.
        next_.store(kBlock, kRelaxed);
        init(pool_.get()[kRoot], 0.0, 0);
    }

    // Per-thread state: RNG, counters and the thread's slice of the node pool.
    struct Worker {
        Rng rng;
        Counters c;
        uint32_t cur = 0, end = 0;
        // Write combining (fused format only): pending deltas of the nodes in the
        // top `combine_depth` levels, published every `combine_every` iterations.
        static constexpr int kPend = 64;
        uint32_t pend_idx[kPend];
        uint64_t pend_delta[kPend];
        int npend = 0;
        uint32_t since_flush = 0;
        Worker(uint64_t seed, int tid) : rng(seed, static_cast<uint64_t>(tid)) {}
    };

    static constexpr bool kFused = is_fused<P>::value;
    static constexpr int kShared = std::is_same_v<P, PlainF64> ? 0 : 1;  // count atomics only
    // Combining applies to the fused format: deltas are integers, so publishing
    // them late or in batches leaves the final sums exactly unchanged.
    void set_combine(int depth, uint32_t every) {
        combine_depth_ = kFused ? depth : 0;
        combine_every_ = every ? every : 1;
    }
    int combine_depth() const { return combine_depth_; }
    void flush(Worker& w) {
        if constexpr (kFused) {
            for (int i = 0; i < w.npend; ++i) {
                at(w.pend_idx[i]).word.fetch_add(w.pend_delta[i], kRelaxed);
                ++w.c.atomics;
                ++w.c.updates;
            }
            w.npend = 0;
            w.since_flush = 0;
        }
    }
    // The low field must not overflow: at most 2 * bias per visit.
    bool pack_capacity_ok(uint64_t visits) const {
        return !kFused || static_cast<double>(visits) * 2.0 * static_cast<double>(bias_) <
                              static_cast<double>(uint64_t{1} << 38);
    }

    // Determinize = false searches the given (fully known) state: the PIMC world.
    template <bool Determinize, bool VirtualLoss>
    void iterate(const G& root, int me, Worker& w) {
        G s = root;
        if constexpr (Determinize) s.determinize(me, w.rng);
        N* path[G::kMaxDepth];
        double loss[G::kMaxDepth];
        int depth = 0;
        N* node = &at(kRoot);
        // Event counts of this iteration live in a local so that they stay in
        // registers: incrementing a counter in memory next to every lock-prefixed
        // RMW adds a fixed cost per update and changes the contention it measures.
        Counters lc;

        while (!s.terminal()) {
            const int mover = s.player();
            const double vl = VirtualLoss ? (mover == me ? -cfg_.virtual_loss : cfg_.virtual_loss) : 0.0;
            const unsigned legal = s.legal_mask();
            uint32_t kid[kActions];
            unsigned missing = 0;
            for (int a = 0; a < kActions; ++a) {
                kid[a] = (legal >> a & 1) ? node->child[a].load(std::memory_order_acquire) : 0;
                if ((legal >> a & 1) && !kid[a]) missing |= 1u << a;
            }
            const bool expand = missing != 0;
            const int a = expand ? nth_bit(missing, w.rng.below(__builtin_popcount(missing)))
                                 : select(kid, mover == me, depth < combine_depth_ ? &w : nullptr);
            N* ch;
            bool created = false;
            if (expand) {
                ch = install(*node, a, vl, w, created);
            } else {
                ch = &at(kid[a]);
            }
            if (!created) {
                if constexpr (kFused) {
                    const uint64_t d = Pack64::kOne + static_cast<uint64_t>(units(vl) + bias_);
                    if (depth < combine_depth_) pend_add(w, index_of(ch), d);
                    else {
                        ch->word.fetch_add(d, kRelaxed);
                        ++lc.atomics;
                        ++lc.updates;
                    }
                } else {
                    ch->visits.fetch_add(1, kRelaxed);
                    lc.atomics += kShared;
                    if constexpr (VirtualLoss) {
                        ch->sum.add(vl, ch->aux, lc);
                        lc.atomics += kShared;
                    }
                }
            }
            path[depth] = ch;
            loss[depth++] = vl;
            s.apply(a);
            node = ch;
            if (expand) break;
        }

        double r = 0;
        for (int k = 0; k < cfg_.playouts; ++k) {
            G t = s;
            while (!t.terminal()) {  // uniform random rollout
                const unsigned m = t.legal_mask();
                t.apply(nth_bit(m, w.rng.below(__builtin_popcount(m))));
            }
            r += t.payoff(me);
        }
        if (cfg_.playouts > 1) r /= cfg_.playouts;
        if constexpr (kFused) {
            // The same rollout code as every format. r * scale is a whole number of
            // chips up to rounding far below 1/2, so llrint recovers it exactly.
            const int64_t chips = units(r);
            for (int i = depth; i-- > 0;) {
                const uint64_t d = static_cast<uint64_t>(chips - units(loss[i]));
                if (i < combine_depth_) pend_add(w, index_of(path[i]), d);
                else {
                    path[i]->word.fetch_add(d, kRelaxed);
                    ++lc.atomics;
                    ++lc.updates;
                }
            }
            if (combine_depth_ && ++w.since_flush >= combine_every_) flush(w);
        } else {
            for (int i = depth; i-- > 0;) {
                path[i]->sum.add(r - loss[i], path[i]->aux, lc);
                lc.atomics += kShared;
            }
        }
        w.c += lc;
    }

    RootStats root_stats() const {
        RootStats out;
        const N& root = at(kRoot);
        for (int a = 0; a < kActions; ++a) {
            const uint32_t k = root.child[a].load(std::memory_order_acquire);
            if (!k) continue;
            load_stats(at(k), out.visits[a], out.sum[a]);
        }
        out.bytes_per_node = sizeof(N);
        return out;
    }
    // Per tree level (1 = children of the root): nodes, total visits, visits of the most
    // visited node. Read after a search; analysis only (Appendix, combining depth).
    std::vector<std::array<uint64_t, 3>> depth_profile() const {
        std::vector<std::array<uint64_t, 3>> out;
        std::vector<uint32_t> level{kRoot}, next;
        while (!level.empty()) {
            next.clear();
            std::array<uint64_t, 3> row{0, 0, 0};
            for (uint32_t i : level)
                for (int a = 0; a < kActions; ++a) {
                    const uint32_t k = at(i).child[a].load(std::memory_order_acquire);
                    if (!k) continue;
                    uint64_t v;
                    double sum;
                    load_stats(at(k), v, sum);
                    ++row[0];
                    row[1] += v;
                    row[2] = std::max(row[2], v);
                    next.push_back(k);
                }
            if (row[0]) out.push_back(row);
            level.swap(next);
        }
        return out;
    }
    const SearchConfig& config() const { return cfg_; }
    const N* root_child(int a) const {  // nullptr if absent; for tests
        const uint32_t k = at(kRoot).child[a].load(std::memory_order_acquire);
        return k ? &at(k) : nullptr;
    }

private:
    static void* zeroed(size_t bytes) {
        void* m = std::aligned_alloc(64, (bytes + 63) & ~size_t{63});
        if (m) std::memset(m, 0, bytes);
        return m;
    }
    struct Free {
        void operator()(N* p) const { std::free(p); }
    };

    N& at(uint32_t i) { return pool_.get()[i]; }
    uint32_t index_of(const N* n) const { return static_cast<uint32_t>(n - pool_.get()); }

    // Reward in fused-format units (exact for rewards that are chips / max pot).
    int64_t units(double x) const { return std::llrint(x * scale_); }
    void load_stats(const N& n, uint64_t& visits, double& sum) const {
        if constexpr (kFused) {
            const uint64_t w = n.word.load(kRelaxed);
            visits = w >> Pack64::kShift;
            const int64_t low = static_cast<int64_t>(w & Pack64::kLowMask);
            sum = static_cast<double>(low - bias_ * static_cast<int64_t>(visits)) / scale_;
        } else {
            visits = n.visits.load(kRelaxed);
            sum = n.sum.get();
        }
    }
    void pend_add(Worker& w, uint32_t idx, uint64_t d) {
        for (int i = 0; i < w.npend; ++i)
            if (w.pend_idx[i] == idx) {
                w.pend_delta[i] += d;
                return;
            }
        if (w.npend == Worker::kPend) flush(w);
        w.pend_idx[w.npend] = idx;
        w.pend_delta[w.npend++] = d;
    }
    uint64_t pending(const Worker& w, uint32_t idx) const {
        for (int i = 0; i < w.npend; ++i)
            if (w.pend_idx[i] == idx) return w.pend_delta[i];
        return 0;
    }
    const N& at(uint32_t i) const { return pool_.get()[i]; }

    static int nth_bit(unsigned m, uint32_t k) {
        while (k--) m &= m - 1;
        return __builtin_ctz(m);
    }
    void init(N& n, double sum, uint64_t visits) const {
        for (auto& c : n.child) c.store(0, kRelaxed);
        if constexpr (kFused) {
            n.word.store(visits * Pack64::kOne +
                             static_cast<uint64_t>(visits ? units(sum) + bias_ : 0),
                         kRelaxed);
        } else {
            n.visits.store(visits, kRelaxed);
            if constexpr (std::is_same_v<P, F64Lock>) n.aux.held.store(0, kRelaxed);
            n.sum.set(sum);
        }
    }

    // UCB1 over fully expanded children. The parent count is the sum of the child
    // counts just read, which avoids a shared counter at every node on the path.
    // With write combining, `own` adds this thread's unpublished deltas.
    int select(const uint32_t* kid, bool maximise, const Worker* own) const {
        double n[kActions] = {0, 0, 0}, sum[kActions] = {0, 0, 0}, total = 0;
        for (int a = 0; a < kActions; ++a) {
            if (!kid[a]) continue;
            if constexpr (kFused) {
                uint64_t w = at(kid[a]).word.load(kRelaxed);
                if (own) w += pending(*own, kid[a]);
                const uint64_t v = w >> Pack64::kShift;
                const int64_t low = static_cast<int64_t>(w & Pack64::kLowMask);
                n[a] = static_cast<double>(v);
                sum[a] = static_cast<double>(low - bias_ * static_cast<int64_t>(v)) / scale_;
            } else {
                n[a] = static_cast<double>(at(kid[a]).visits.load(kRelaxed));
                sum[a] = at(kid[a]).sum.get();
            }
            total += n[a];
        }
        const double lg = std::log(total);
        int best = -1;
        double bv = 0;
        for (int a = 0; a < kActions; ++a) {
            if (!kid[a]) continue;
            double q = sum[a] / n[a];
            if (!maximise) q = -q;
            const double u = q + cfg_.ucb_c * std::sqrt(lg / n[a]);
            if (best < 0 || u > bv) best = a, bv = u;
        }
        return best;
    }

    // Add child a with CAS. On failure use the winner's node and recycle ours.
    N* install(N& parent, int a, double vl, Worker& w, bool& created) {
        if (w.cur == w.end) {
            w.cur = next_.fetch_add(kBlock, kRelaxed);
            w.end = w.cur + kBlock;
            if (w.end > cfg_.pool_nodes) {
                std::fprintf(stderr, "node pool exhausted\n");
                std::abort();
            }
        }
        const uint32_t idx = w.cur;
        N& fresh = at(idx);
        init(fresh, vl, 1);  // born with its first visit (and virtual loss) applied
        uint32_t expect = 0;
        if (parent.child[a].compare_exchange_strong(expect, idx, std::memory_order_acq_rel,
                                                    std::memory_order_acquire)) {
            ++w.cur;
            ++w.c.nodes;
            created = true;
            return &fresh;
        }
        ++w.c.lost_expansions;
        return &at(expect);
    }

    SearchConfig cfg_;
    std::unique_ptr<N[], Free> pool_;
    double scale_;   // fused format: units per unit of reward
    int64_t bias_;   // fused format: virtual loss in units
    int combine_depth_ = 0;
    uint32_t combine_every_ = 1;
    alignas(64) std::atomic<uint32_t> next_{kBlock};  // apart from the read-mostly fields
};

}  // namespace pm
