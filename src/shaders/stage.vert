#version 330
in vec3 point,normal;
in vec4 r0,r1,r2,r3,tint,mat;
uniform mat4 vp,sunvp;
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
}
