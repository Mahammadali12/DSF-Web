// FFmpeg's Bink demuxer reads the in-memory stream supplied by BinkOpen.
// Return tightly packed Y, Cr, Cb, [A] in the order expected by movies.inc.
extern "C" {
#include <libavformat/avformat.h>
#include <libavcodec/avcodec.h>
#include <libswresample/swresample.h>
}
#include <emscripten.h>
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <vector>

struct Track {
    AVCodecContext *codec=nullptr;
    SwrContext *swr=nullptr;
    std::vector<int16_t> samples;
    ~Track(){swr_free(&swr);avcodec_free_context(&codec);}
};
struct Clip {
    unsigned char *data;
    int size, pos=0;
    AVIOContext *io=nullptr;
    AVFormatContext *file=avformat_alloc_context();
    AVPacket *packet=av_packet_alloc();
    AVFrame *frame=av_frame_alloc();
    Track tracks[33];
    std::vector<uint8_t> planes;
    std::vector<int16_t> stereo;
    unsigned number=0;
    bool audioOnly=false;

    ~Clip(){
        av_packet_free(&packet);
        av_frame_free(&frame);
        avformat_close_input(&file);
        if(io)av_freep(&io->buffer);
        avio_context_free(&io);
    }
    static int read(void *opaque,uint8_t *dst,int bytes){
        Clip &c=*(Clip*)opaque;
        int n=std::min(c.size-c.pos,bytes);
        if(n<=0)return AVERROR_EOF;
        memcpy(dst,c.data+c.pos,n);
        c.pos+=n;
        return n;
    }
    static int64_t seek(void *opaque,int64_t off,int how){
        Clip &c=*(Clip*)opaque;
        if(how==AVSEEK_SIZE)return c.size;
        if(how==SEEK_CUR)off+=c.pos;
        if(how==SEEK_END)off+=c.size;
        if(off<0||off>c.size)return -1;
        return c.pos=int(off);
    }
    bool open(bool mute){
        io=avio_alloc_context((uint8_t*)av_malloc(32768),32768,0,this,read,nullptr,seek);
        if(!io||!file||!frame||!packet)return false;
        file->pb=io;
        if(avformat_open_input(&file,nullptr,av_find_input_format("bink"),nullptr)<0||
           file->nb_streams>33||!file->nb_streams)return false;
        for(unsigned i=0;i<file->nb_streams;i++){
            auto *s=file->streams[i];
            if(!i&&audioOnly)continue;
            if(i&&(mute||s->id>4))continue;
            auto *decoder=avcodec_find_decoder(s->codecpar->codec_id);
            if(!decoder)return false;
            auto *c=tracks[i].codec=avcodec_alloc_context3(decoder);
            if(!c||avcodec_parameters_to_context(c,s->codecpar)<0||
               avcodec_open2(c,decoder,nullptr)<0)return false;
            if(i){
                AVChannelLayout stereoLayout=AV_CHANNEL_LAYOUT_STEREO;
                auto &swr=tracks[i].swr;
                if(swr_alloc_set_opts2(&swr,&stereoLayout,AV_SAMPLE_FMT_S16,48000,
                    &c->ch_layout,c->sample_fmt,c->sample_rate,0,nullptr)<0||swr_init(swr)<0)return false;
            }
        }
        return true;
    }
    bool next(){
        while(av_read_frame(file,packet)>=0){
            int index=packet->stream_index;
            if(!index&&audioOnly){
                // Use the same video packet boundaries and mix calculation
                // as the combined decoder, without decoding video twice.
                av_packet_unref(packet);
                mix();
                return true;
            }
            auto &t=tracks[index];
            if(!t.codec){av_packet_unref(packet);continue;}
            int rc=avcodec_send_packet(t.codec,packet);
            av_packet_unref(packet);
            if(rc<0)return false;
            while((rc=avcodec_receive_frame(t.codec,frame))>=0){
                if(!index){
                    planes.clear();
                    bool alpha=frame->format==AV_PIX_FMT_YUVA420P;
                    if(!alpha&&frame->format!=AV_PIX_FMT_YUV420P)return false;
                    for(int k:{0,2,1,3}){
                        if(k==3&&!alpha)break;
                        bool small=k==1||k==2;
                        int width=small?(frame->width+1)/2:frame->width;
                        int height=small?(frame->height+1)/2:frame->height;
                        for(int y=0;y<height;y++){
                            auto *p=frame->data[k]+y*frame->linesize[k];
                            planes.insert(planes.end(),p,p+width);
                        }
                    }
                    mix();
                    return true;
                }
                int count=swr_get_out_samples(t.swr,frame->nb_samples);
                if(count<0)return false;
                size_t base=t.samples.size();
                t.samples.resize(base+2*count);
                uint8_t *out=(uint8_t*)(t.samples.data()+base);
                int n=swr_convert(t.swr,&out,count,(const uint8_t**)frame->extended_data,frame->nb_samples);
                if(n<0)return false;
                t.samples.resize(base+2*n);
            }
            if(rc!=AVERROR(EAGAIN))return false;
        }
        return false;
    }
    void mix(){
        auto rate=file->streams[0]->avg_frame_rate;
        auto end=[&](int n){return int64_t(n)*48000*rate.den/rate.num;};
        int count=2*(end(number+1)-end(number));
        number++;
        stereo.clear();
        for(unsigned i=1;i<file->nb_streams;i++){
            auto &s=tracks[i].samples;
            if(s.empty())continue;
            stereo.resize(count);
            int take=std::min(count,int(s.size()));
            for(int j=0;j<take;j++)stereo[j]=std::clamp(int(stereo[j])+s[j],-32768,32767);
            s.erase(s.begin(),s.begin()+take);
        }
    }
};
extern "C" {
EMSCRIPTEN_KEEPALIVE Clip *movie_open(uint8_t *data,int size,int mute){
    auto *c=new Clip;
    c->data=data;c->size=size;
    if(c->open(mute))return c;
    delete c;return nullptr;
}
EMSCRIPTEN_KEEPALIVE Clip *movie_open_audio(uint8_t *data,int size){
    auto *c=new Clip;
    c->data=data;c->size=size;c->audioOnly=true;
    if(c->open(false))return c;
    delete c;return nullptr;
}
EMSCRIPTEN_KEEPALIVE int movie_next_audio(Clip *c){return c->audioOnly&&c->next();}
EMSCRIPTEN_KEEPALIVE void movie_close(Clip *c){delete c;}
EMSCRIPTEN_KEEPALIVE int movie_next(Clip *c){return c->next()?c->planes.size():0;}
EMSCRIPTEN_KEEPALIVE uint8_t *movie_pixels(Clip *c){return c->planes.data();}
EMSCRIPTEN_KEEPALIVE int16_t *movie_audio(Clip *c){return c->stereo.data();}
EMSCRIPTEN_KEEPALIVE int movie_bytes(Clip *c){return c->stereo.size()*2;}
}
