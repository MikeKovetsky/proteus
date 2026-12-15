// Original line icons on a 24-unit grid.
const paths = {
 box:'M12 2 3 7v10l9 5 9-5V7L12 2Zm0 20V12m9-5-9 5-9-5',
 chip:'M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3m-6 14v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
 walk:'M15 3a1.7 1.7 0 1 1-3.4 0 1.7 1.7 0 0 1 3.4 0ZM5 12l2-4 5-1 3 4 4 1m-7-5-2 8-3 6m4-8 4 3 2 6',
 book:'M12 6Q9 3 2 5v14q5-2 10 1 5-3 10-1V5q-7-2-10 1Zm0 0v14',
 mute:'M3 9h4l5-5v16l-5-5H3ZM16 10l5 5m0-5-5 5',
 volume:'M3 9h4l5-5v16l-5-5H3Zm13-1q4 4 0 8m3-11q7 7 0 14',
 expand:'M4 10V4h6m4 0h6v6m0 4v6h-6m-4 0H4v-6',
 collapse:'M10 4v6H4m10-6v6h6m-6 10v-6h6m-10 6v-6H4',
 frame:'M3 8V4h4m10 0h4v4m0 8v4h-4m-10 0H3v-4m12.5-4a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0',
 plus:'M5 12h14M12 5v14',minus:'M5 12h14',close:'M5 5l14 14M5 19 19 5',
 pointer:'M4 3l16 8-7 2-3 7L4 3Zm9 10 6 7',mouse:'M6 9a6 6 0 1 1 12 0v6a6 6 0 0 1-12 0ZM12 7v4',
 orbit:'M20 14c4-3 1-7-8-7S0 11 4 14c3 2 6 2 9 2m-3-3 3 3-3 3M12 4v1',
 wave:'M2 12h4l3-8 5 16 3-8h5',
 sliders:'M3 6h4m4 0h10M3 12h10m4 0h4M3 18h4m4 0h10M11 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0Zm6 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0Zm-6 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z',
 reset:'M3 4v6h6M3.5 10a8.5 8.5 0 1 1 1 7',
 play:'M6 4.8v14.4q0 1.6 1.5.8l12-7q1.6-1 0-2l-12-7Q6 3.2 6 4.8Z',
 receipt:'M5 3h14v18l-3.5-2-3.5 2-3.5-2L5 21ZM9 8h6m-6 5h4',
 ok:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM7.5 12l3 3 6-6',
 bad:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM8.7 8.7l6.6 6.6m0-6.6-6.6 6.6',
 download:'M12 3v12m-4-4 4 4 4-4M4 16v4h16v-4',
};
export const icon = key => '<svg viewBox="0 0 24 24" fill="'+(key==='play'?'currentColor':'none')+'" aria-hidden="true" stroke="currentColor" stroke-width="1.75" stroke-linejoin="round" stroke-linecap="round"><path d="'+paths[key]+'"/></svg>';
