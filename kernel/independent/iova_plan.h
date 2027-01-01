#ifndef GHOST_IOVA_PLAN_H
#define GHOST_IOVA_PLAN_H
#include <stdint.h>
#define IOVA_PAGE_SIZE 4096u
#define IOVA_MAX_PAGES 1024u
#define IOVA_WORDS (IOVA_MAX_PAGES/64u)
/* Pure reservation metadata. Caller owns serialization; freeing a hardware
 * mapping requires device quiescence and a completed invalidation first.
 * This module does not touch page tables, MMIO or device registers. */
struct iova_window {uint64_t base;unsigned pages;};
struct iova_occupancy {uint64_t words[IOVA_WORDS];};
static inline int iova_window_valid(struct iova_window w){
    return w.pages&&w.pages<=IOVA_MAX_PAGES&&!(w.base&(IOVA_PAGE_SIZE-1))&&
           w.base<=UINT64_MAX-(uint64_t)w.pages*IOVA_PAGE_SIZE;
}
static inline int iova_used(const struct iova_occupancy *b,unsigned i){
    return (b->words[i/64]>>(i%64))&1u;
}
static inline void iova_mark(struct iova_occupancy *b,unsigned i){
    b->words[i/64]|=UINT64_C(1)<<(i%64);
}
/* Mask the unused tail without ever shifting by a full word. */
static inline uint64_t iova_free_word(const struct iova_occupancy *b,unsigned word,unsigned pages){
    unsigned remaining=pages-word*64;
    uint64_t free=~b->words[word];
    if(remaining<64)free&=(UINT64_C(1)<<remaining)-1;
    return free;
}
/* Check capacity before writing any outputs. Stop as soon as the request
 * fits; no popcount runtime helper is needed by the freestanding kernel. */
static inline int iova_pick_scatter(struct iova_window w,const struct iova_occupancy *b,unsigned n,unsigned *out){
    if(!iova_window_valid(w)||!b||!out||!n||n>w.pages)return 0;
    unsigned words=(w.pages+63)/64,needed=n;
    for(unsigned j=0;j<words&&needed;j++){
        uint64_t bits=iova_free_word(b,j,w.pages);
        while(bits&&needed){bits&=bits-1;needed--;}
    }
    if(needed)return 0;
    unsigned placed=0;
    for(unsigned j=0;j<words&&placed<n;j++){
        uint64_t bits=iova_free_word(b,j,w.pages);
        while(bits&&placed<n){
            out[placed++]=j*64+(unsigned)__builtin_ctzll(bits);
            bits&=bits-1;
        }
    }
    return 1;
}
/* Find the next matching page in [from,end), or return end. Only whole
 * bitmap words are loaded; bits beyond the requested range cannot match. */
static inline unsigned iova_next_bit(const struct iova_occupancy *b,unsigned from,unsigned end,int busy){
    for(unsigned word=from/64;word*64<end;word++){
        uint64_t bits=busy?b->words[word]:~b->words[word];
        if(word==from/64)bits&=UINT64_MAX<<(from%64);
        if(bits){
            unsigned i=word*64+(unsigned)__builtin_ctzll(bits);
            return i<end?i:end;
        }
    }
    return end;
}
/* Contiguous placement honors absolute IOVA alignment and an optional
 * power-of-two boundary (in pages), e.g. a controller segment boundary. */
static inline int iova_pick_extent(struct iova_window w,const struct iova_occupancy *b,
                                   unsigned n,unsigned alignment,unsigned boundary,unsigned *out){
    if(!iova_window_valid(w)||!b||!out||!n||n>w.pages||!alignment||
       (alignment&(alignment-1))||(boundary&&(boundary&(boundary-1)))||(boundary&&n>boundary))return 0;
    /* Page numbers are at most 52 bits. Keep alignment arithmetic wide
     * even when the caller requests the largest unsigned power of two. */
    uint64_t first=w.base/IOVA_PAGE_SIZE,mask=alignment-1;
    unsigned limit=w.pages-n+1;
    for(unsigned cursor=0;cursor<limit;){
        unsigned free=iova_next_bit(b,cursor,limit,0);
        if(free==limit)return 0;
        uint64_t start=(first+free+mask)&~mask;
        if(boundary&&(start&(boundary-1))>boundary-n)
            start=(start+boundary-1)&~(uint64_t)(boundary-1);
        if(start-first>=limit)return 0;
        unsigned i=(unsigned)(start-first);
        unsigned conflict=iova_next_bit(b,i,i+n,1);
        if(conflict==i+n){*out=i;return 1;}
        /* Every later start through this occupied page would overlap it. */
        cursor=conflict+1;
    }
    return 0;
}
#endif
