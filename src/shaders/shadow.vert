#version 330
in vec3 point,normal;
in vec4 r0,r1,r2,r3;
uniform mat4 sunvp;
void main(){
    float b=max(0.,r3.w);
    vec4 q=vec4(point*(r3.xyz*.5-b)+normal*b,1.);
    gl_Position=sunvp*vec4(dot(q,r0),dot(q,r1),dot(q,r2),1.);
}
