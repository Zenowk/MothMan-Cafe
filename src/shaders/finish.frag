#version 330
in vec2 uv;
uniform sampler2D base,zmap,label;
uniform vec4 params,retro;
uniform vec2 clock,caption;
out vec4 finalColor;
float depth(vec2 p){return 5.4/(90.-texture(zmap,p).r*89.94);}
float noise(vec2 p){return fract(52.982*fract(dot(p,vec2(.06711,.00584))));}
const float bayer[16]=float[16](
    0./16., 8./16., 2./16.,10./16.,
   12./16., 4./16.,14./16., 6./16.,
    3./16.,11./16., 1./16., 9./16.,
   15./16., 7./16.,13./16., 5./16.
);
void main(){
    float width=float(textureSize(base,0).x);
    vec2 scale=vec2(1.,width/float(textureSize(base,0).y));
    float time=clock.x;
    vec2 p=uv;
    p.x+=clock.y*(noise(vec2(floor(uv.y*61.),floor(time*24.)))-.5)*.032;
    vec3 col;
    if(retro.x>0.){
        vec2 px=vec2(max(64.,retro.x*scale.y),max(64.,retro.x));
        if(retro.w>0.){
            float band=step(.96,noise(vec2(floor(uv.y*48.),floor(time*15.))));
            p.x+=retro.w*band*(noise(vec2(uv.y*120.,time*31.))-.5)*.025;
        }
        vec2 qp=(floor(p*px)+.5)/px;
        col=texture(base,qp).rgb;
        if(retro.w>0.){
            float split=retro.w*.0032;
            col.r=mix(col.r,texture(base,qp+vec2(split,0.)).r,.65);
            col.b=mix(col.b,texture(base,qp-vec2(split,0.)).b,.65);
        }
        col*=params.z*(1.06-.68*dot(qp-.5,qp-.5));
        col=sqrt(max(vec3(0.),col));
        col=mix(vec3(dot(col,vec3(.25,.65,.1))),col,1.08);
        col=col*1.065-.037;
        if(retro.y>0.){
            vec2 g=floor(p*px);
            int idx=int(mod(g.x,4.))+4*int(mod(g.y,4.));
            float d=bayer[idx]-.5;
            vec3 q=floor(clamp(col+d/31.,0.,1.)*31.+.5)/31.;
            col=mix(col,q,retro.y);
        }
        if(retro.z>0.){
            float scan=1.-retro.z*(.5-.5*cos(p.y*px.y*6.28318));
            col*=scan;
        }
        if(retro.w>0.){
            float snow=(noise(floor(p*px)+fract(time)*713.)-.5)*.14*retro.w;
            col+=snow;
        }
        col=mix(col,vec3(1.),params.w);
    }else{
        float z=depth(p), focus=params.x;
        float blur=clamp(abs(1.-focus/z)-.10,0.,1.)*.0075;
        col=texture(base,p).rgb;
        float ao=0.;
        vec3 bloom=vec3(0.);
        vec2 d=vec2(.86,.51);
        for(int i=0;i<12;i++){
            d=mat2(-.737,.676,-.676,-.737)*d;
            float r=(float(i)+.5)/12.;
            vec2 offset=d*scale;
            col+=texture(base,p+offset*sqrt(r)*blur).rgb;
            float dz=(z-depth(p+offset*(.0015+.023*r)))/z;
            ao+=smoothstep(.002,.025,dz)*(1.-smoothstep(.03,.16,dz));
            bloom+=max(vec3(0.),texture(base,p+offset*(.002+r*r*.045)).rgb-.83);
        }
        col=(col/13.)*(1.-ao*.048)+bloom*.027;
        col*=params.z*(1.06-.68*dot(p-.5,p-.5));
        col=sqrt(max(vec3(0.),col));
        col=mix(vec3(dot(col,vec3(.25,.65,.1))),col,1.12);
        col=col*1.065-.037;
        col+=.014*(noise(gl_FragCoord.xy+fract(time)*900.)-.5);
        if(clock.y>0.){
            col.r=mix(col.r,sqrt(texture(base,p+vec2(.008,0.)).r),clock.y);
            col.b=mix(col.b,sqrt(texture(base,p-vec2(.008,0.)).b),clock.y);
        }
        col=mix(col,vec3(1.),params.w);
    }
    if(caption.x>0.){
        vec2 cap_center=scale.y>1.0?vec2(.50,.14):vec2(.48,.315);
        vec2 coord=(uv-cap_center)*vec2(1.,-8./scale.y)/caption.x+.5;
        if(all(lessThan(abs(coord-.5),vec2(.5)))){
            vec4 ink=texture(label,coord);
            col=mix(col,ink.rgb,ink.a*caption.y);
        }
    }
    finalColor=vec4(col,1.);
}
