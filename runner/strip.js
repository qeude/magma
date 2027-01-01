import { transform } from 'sucrase';
globalThis.__strip = s => transform(s, { transforms: ['typescript'], disableESTransforms: true }).code;
