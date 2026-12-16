#version 330
in vec3 point,normal;
in vec4 r0,r1,r2,r3,tint,mat;
uniform mat4 vp,sunvp;
uniform float vertex_snap;
out vec3 P,N,shadowpos;
out vec2 uv;
flat out vec4 color,matp;
flat out float tex;
void main(){
    mat3 R=transpose(mat3(r0.xyz,r1.xyz,r2.xyz));
    vec3 s=r3.xyz*.5;
    float b=max(0.,r3.w);
    P=R*(point*(s-b)+normal*b)+vec3(r0.w,r1.w,r2.w);
    N=R*(r3.w == -1. ? normal/s : normal);
    uv=point.xy*vec2(.5,-.5)+.5;
    color=tint;
    matp=mat;
    tex=-2.-r3.w;
    shadowpos=(sunvp*vec4(P,1.)).xyz*.5+.5;
    gl_Position=vp*vec4(P,1.);
    if(vertex_snap>0.&&gl_Position.w>.001){
        vec2 grid=vec2(vertex_snap,vertex_snap*1.7778);
        gl_Position.xy=floor(gl_Position.xy/gl_Position.w*grid+.5)/grid*gl_Position.w;
    }
}
