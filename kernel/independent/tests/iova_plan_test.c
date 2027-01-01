#include <assert.h>
#include <stdio.h>
#include "iova_plan.h"
static void partial_words(void){
    struct iova_occupancy b={0};
    unsigned out[IOVA_MAX_PAGES];
    for(unsigned pages=1;pages<=IOVA_MAX_PAGES;pages++){
        struct iova_window w={0x1000000,pages};
        unsigned tail=pages-1;
        /* All higher slots are free but outside the logical window. */
        out[0]=out[1]=9999;
        assert(!iova_pick_scatter(w,&b,2,out)&&out[0]==9999&&out[1]==9999);
        assert(iova_pick_scatter(w,&b,1,out)&&out[0]==tail&&out[1]==9999);
        assert(iova_pick_extent(w,&b,1,1,0,out)&&out[0]==tail);
        iova_mark(&b,tail);
        out[0]=9999;
        assert(!iova_pick_scatter(w,&b,1,out)&&out[0]==9999);
        assert(!iova_pick_extent(w,&b,1,1,0,out)&&out[0]==9999);
    }
}
static void extent_edges(void){
    struct iova_occupancy b={0};
    struct iova_window w={0x1000000+4096,194};
    unsigned start=9999;
    /* An occupied bit at the end of a candidate invalidates every start
     * through that page. The first valid extent spans two more words. */
    iova_mark(&b,63);
    assert(iova_pick_extent(w,&b,66,1,0,&start)&&start==64);
    assert(iova_pick_extent(w,&b,64,1,128,&start)&&start==127);
    assert(iova_pick_extent(w,&b,64,64,128,&start)&&start==127);
    start=9999;
    assert(!iova_pick_extent(w,&b,65,64,64,&start)&&start==9999);
    assert(!iova_pick_extent(w,&b,1,UINT32_C(1)<<31,0,&start)&&start==9999);
    w=(struct iova_window){UINT64_MAX-((uint64_t)130*4096+4095),130};
    b=(struct iova_occupancy){0};
    assert(iova_pick_extent(w,&b,64,64,0,&start)&&start==3);
    assert(!iova_pick_extent(w,&b,64,UINT32_C(1)<<31,0,&start)&&start==3);
}
int main(void){
    partial_words();
    extent_edges();
    struct iova_window w={0x1000000,512};
    struct iova_occupancy b={0};unsigned slots[IOVA_MAX_PAGES],start=999;
    assert(iova_pick_scatter(w,&b,512,slots));
    for(unsigned i=0;i<512;i++)assert(slots[i]==i);
    for(unsigned i=0;i<512;i+=2)iova_mark(&b,i);
    assert(iova_pick_scatter(w,&b,256,slots));
    for(unsigned i=0;i<256;i++)assert(slots[i]==2*i+1);
    slots[0]=999;assert(!iova_pick_scatter(w,&b,257,slots)&&slots[0]==999);
    assert(!iova_pick_extent(w,&b,2,1,0,&start)&&start==999);
    b=(struct iova_occupancy){0};w.base+=4096;
    assert(iova_pick_extent(w,&b,8,8,16,&start)&&start==7);
    iova_mark(&b,7);assert(iova_pick_extent(w,&b,8,8,16,&start)&&start==15);
    assert(!iova_pick_extent(w,&b,17,1,16,&start));
    assert(!iova_pick_extent(w,&b,1,3,0,&start));
    assert(!iova_pick_extent(w,&b,1,1,3,&start));
    assert(!iova_window_valid((struct iova_window){UINT64_MAX-4095,1}));
    assert(!iova_window_valid((struct iova_window){0x1000001,16}));
    assert(!iova_window_valid((struct iova_window){0,IOVA_MAX_PAGES+1}));
    /* The only free extent crosses the 512-page hardware leaf boundary. */
    w=(struct iova_window){0x1000000,IOVA_MAX_PAGES};
    b=(struct iova_occupancy){0};
    assert(iova_pick_scatter(w,&b,IOVA_MAX_PAGES,slots));
    for(unsigned i=0;i<IOVA_MAX_PAGES;i++)assert(slots[i]==i);
    for(unsigned i=0;i<IOVA_MAX_PAGES;i++)if(i<510||i>513)iova_mark(&b,i);
    start=999;
    assert(!iova_pick_extent(w,&b,4,1,512,&start)&&start==999);
    assert(iova_pick_extent(w,&b,4,1,0,&start)&&start==510);
    assert(iova_pick_scatter(w,&b,4,slots)&&slots[0]==510&&slots[3]==513);
    slots[0]=999;assert(!iova_pick_scatter(w,&b,5,slots)&&slots[0]==999);
    puts("IOVA scatter/extent planner, fragmentation, alignment, boundary and overflow fixtures PASS");
}
