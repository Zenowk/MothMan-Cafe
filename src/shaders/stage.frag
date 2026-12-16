#version 330
in vec3 P,N,shadowpos;
in vec2 uv;
flat in vec4 color,matp;
flat in float tex;
uniform sampler2DArray images;
uniform sampler2DShadow shadows;
uniform vec3 eye,light,fog_color;
uniform float night,tex_quant,fog_density;
uniform int light_count;
uniform vec4 light_pos[4];
uniform vec4 light_col[4];
out vec4 frag;
float visibility(float nl){
    if(any(greaterThan(abs(shadowpos.xy-.5),vec2(.49)))) return 1.;
    float sum=0.;
    for(int i=-1;i<=1;i++) for(int j=-1;j<=1;j++){
        vec3 coord=shadowpos+vec3(vec2(i,j)*.00057,-.00022-.00048*(1.-nl));
        sum+=texture(shadows,coord);
    }
    return sum/9.;
}
void main(){
    vec3 albedo=color.rgb;
    if(tex>=0.){
        vec2 tuv=uv;
        if(tex_quant>0.) tuv=(floor(tuv*tex_quant)+.5)/tex_quant;
        vec4 p=texture(images,vec3(tuv,tex));
        if(p.a<.48) discard;
        albedo=p.rgb;
    }
    vec3 n=normalize(N),v=normalize(eye-P);
    float nl=max(0.,dot(n,light));
    float sun=visibility(nl);
    float rim=pow(1.-max(0.,dot(n,v)),3.)*max(0.,dot(n,normalize(vec3(1,.7,-.5))));
    vec3 hemi=mix(vec3(.38,.26,.25),vec3(.62,.78,1.),n.y*.5+.5);
    vec3 tint=mix(vec3(1.0,.93,.88),vec3(.19,.37,.69),night);
    vec3 direct=mix(vec3(1.08,.86,.57),vec3(.18,.73,1.4),night);
    vec3 lighting=hemi*tint+direct*sun*nl+vec3(.12,.095,.1)*max(0.,dot(n,v));
    vec3 base=albedo*albedo;
    vec3 res=base*lighting;
    res+=mix(vec3(1.,.75,.42),vec3(.18,.84,1.65),night)*rim*.85;
    res+=.14*sun*pow(max(0.,dot(n,normalize(v+light))),48.);
    for(int i=0;i<4;i++){
        if(i>=light_count) break;
        vec3 Lvec=light_pos[i].xyz-P;
        float dist=length(Lvec);
        float rad=max(.1,light_pos[i].w);
        if(dist<rad){
            float att=pow(1.-dist/rad,1.65)*light_col[i].w;
            float lnl=max(0.,dot(n,Lvec/max(dist,1e-4)));
            res+=base*light_col[i].rgb*att*lnl;
        }
    }
    res=mix(res,base,min(1.,color.w))+base*max(0.,color.w-1.);
    float dens=fog_density>0.?fog_density:.024;
    float fog=1.-exp(-max(0.,length(eye-P)-6.)*dens);
    vec3 fc=fog_color.r>=0.?fog_color:mix(vec3(.64,.78,.99),vec3(.035,.12,.29),night);
    frag=vec4(mix(res,fc,fog),1.);
}
