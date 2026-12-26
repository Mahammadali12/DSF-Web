// Translate full-resolution render targets only. Source textures remain unchanged.
static void scale_command(Header hd,unsigned char *p){
    auto adjust=[](ImageInfo &i){
        if(i.width==1280 && i.height==720){i.width=960;i.height=540;return true;}
        return false;
    };
    auto rect=[](int *r){for(int i=0;i<4;i++)r[i]=r[i]*3/4;};
    static std::unordered_map<unsigned,bool> scaled;
    if(hd.op==TARGET||hd.op==DEPTH_TARGET){
        auto &i=*(ImageInfo*)p;
        scaled[hd.id]=adjust(i);
    }else if(hd.op==VIEWPORT && current && scaled[current]){
        auto &v=*(Viewport*)p;
        v.x=v.x*3/4;v.y=v.y*3/4;v.width=v.width*3/4;v.height=v.height*3/4;
    }else if(hd.op==BLIT){
        auto &b=*(Stretch*)p;
        if(!hd.id||scaled[hd.id])rect(b.src);
        if(b.to && adjust(b.image)){scaled[b.to]=true;rect(b.dst);}
    }else if(hd.op==FILL){
        auto &f=*(Fill*)p;
        if(adjust(f.image)){scaled[hd.id]=true;rect(f.rect);}
    }else if(hd.op==DRAW && current && scaled[current]){
        auto &s=*(Pipeline*)p;
        if(s.scissor)rect(s.clip);
    }else if(hd.op==RELEASE)scaled.erase(hd.id);
}
