// Helper functions
// OSX seems to be using very strict compiler setting which demand the function
// prototype be defined before the function is implemented.  It seems like we
// only need the function prototype for helper methods, not kernels that are
// used directly.

#include <kernel_utils/matrix.cl>
#include <kernel_utils/vertexframe.cl>

//------------------------------------------------------------------------------
__kernel void tangentConstraintKernel(
    __global float* iOutPos,                                // arg 0
    __global const float* iInPos,                           // arg 1
    __global const unsigned char* iPinned,                  // arg 2
    __global const unsigned int* iFrameIndexer,             // arg 3
    __global const unsigned int* iFramePairs,               // arg 4
    const float iInwardConstraint,                          // arg 5
    const float iOutwardConstraint,                         // arg 6
    const uint iAffectCount)                                // arg 7
{
    const unsigned int aid = get_global_id(0);
    if ( aid >= iAffectCount ) return;

    if (iPinned && iPinned[aid])
        return;

    const float3 normal = vfrm_normal(aid, iInPos, iFrameIndexer, iFramePairs);

    float3 currentPos = vload3(aid, iOutPos);

    const float3 initialPos = vload3(aid, iInPos);
    const float3 displacement = currentPos-initialPos;

    const float d = dot(displacement, normal);

    if (d < 0.0) {
        const float3 offset = (iInwardConstraint*d)*normal;
        currentPos -= offset;
        vstore3(currentPos, aid, iOutPos);
    } else if (d > 0.0) {
        const float3 offset = (iOutwardConstraint*d)*normal;
        currentPos -= offset;
        vstore3(currentPos, aid, iOutPos);
    }

}

//------------------------------------------------------------------------------
__kernel void tangentConstraintWithAffectMapKernel(
    __global float* iOutPos,
    __global const float* iInPos,
    __global const unsigned int* iAffectMap,
    __global const unsigned char* iLocked,
    __global const unsigned int* iFrameIndexer,
    __global const unsigned int* iFramePairs,
    const float iInwardConstraint,
    const float iOutwardConstraint,
    const float iDamping,
    const uint iAffectCount)
{
    const unsigned int aid = get_global_id(0);
    if ( aid >= iAffectCount ) return;

    if (iLocked && iLocked[aid])
        return;

    const float3 normal = iAffectMap ?
                            vfrm_normal(aid, iInPos, iFrameIndexer, iFramePairs) :
                            vfrm_normal_with_affectmap(aid, iInPos, iAffectMap, iFrameIndexer, iFramePairs);

    const unsigned int vid = (iAffectMap ? iAffectMap[aid] : aid);
    float3 currentPos = vload3(vid, iOutPos);

    const float3 initialPos = vload3(vid, iInPos);
    const float3 displacement = currentPos-initialPos;

    const float d = dot(displacement, normal);
    float rConstraint = 0.0;
    if (d < 0.0) {
        rConstraint = iInwardConstraint;
    } else if (d > 0.0) {
        rConstraint = iOutwardConstraint;
    } else {
        return;
    }

    const float3 offset = (rConstraint*d)*normal;
    if (iDamping > 0.0) {
        const float3 basePos = currentPos + rConstraint*(initialPos-currentPos);
        currentPos -= offset;
        currentPos += iDamping*(basePos - currentPos);
    } else {
        currentPos -= offset;
    }
    vstore3(currentPos, vid, iOutPos);
}

//------------------------------------------------------------------------------
__kernel void averageVertKernel(
    __global float* iOutPos ,                               // arg 0
    __global const float* iInPos,                           // arg 1
    __global const unsigned char* iPinned,                  // arg 2
    const float iLambda,                                    // arg 3
    __global const unsigned int* iIndexer,                  // arg 4
    __global const unsigned int* iConnections,              // arg 5
    __global const float* iWeights,                         // arg 6
     const uint iAffectCount)                               // arg 7
{
    const unsigned int aid = get_global_id(0);
    if ( aid >= iAffectCount ) return;

    const float3 initialPos = vload3(aid, iInPos);

    if (iPinned) {
        if (iPinned[aid]) {
            vstore3(initialPos, aid , iOutPos);
            return;
        }
    }

    const unsigned int s = iIndexer[aid];
    const unsigned int e = iIndexer[aid+1];
    if (s == e) {
        vstore3(initialPos, aid , iOutPos);
        return;
    }

    float3 neighborSum = (float3)(0.0f, 0.0f, 0.0f);
    if (iWeights) {
        for (unsigned int c = s; c < e; ++c) {
            float3 np = vload3(iConnections[c], iInPos);
            neighborSum = neighborSum + (iWeights[c] * np);
        }
    } else {
        for (unsigned int c = s; c < e; ++c) {
            float3 np = vload3(iConnections[c], iInPos);
            neighborSum = neighborSum + np;
        }
    }

    neighborSum /= (float)(e-s);
    const float3 pos = initialPos + iLambda * (neighborSum - initialPos);
    vstore3(pos, aid , iOutPos);
}

//------------------------------------------------------------------------------
__kernel void applyDisplacementKernel(
    __global float* iResultVerts,                           // arg 0
    __global const float* iSourceVerts,                     // arg 1
    __global float* iDisplacements,                         // arg 2
    const float3 iWeightedScale,                            // arg 3
    __global const unsigned int* iFrameIndexer,             // arg 4
    __global const unsigned int* iFramePairs,               // arg 5
    const uint iAffectCount)                                // arg 6
{
    const unsigned int aid = get_global_id(0);
    if ( aid >= iAffectCount ) return;

    const float3 displacement = vload3(aid, iDisplacements);

    const float3 dir = (float3)(displacement.x * iWeightedScale.x,
                                displacement.y * iWeightedScale.y,
                                displacement.z * iWeightedScale.z);

    const float16 frame = vfrm_matrix(aid, iSourceVerts, iFrameIndexer, iFramePairs);
    vstore3(mtx_pt_mult_affine( frame, dir ), aid, iResultVerts);
}

//------------------------------------------------------------------------------
__kernel void calculateVertexNormalsKernel(
    __global float* iNormals,
    __global const float* iInPos,
    __global const unsigned int* iFrameIndexer,
    __global const unsigned int* iFramePairs,
    const uint iAffectCount)
{
    const unsigned int aid = get_global_id(0);
    if ( aid >= iAffectCount ) return;

    vstore3(vfrm_normal(aid, iInPos, iFrameIndexer, iFramePairs), aid, iNormals);
}

//------------------------------------------------------------------------------
__kernel void averageNormalsKernel(
    __global float* iOutNormals,
    __global const float* iInNormals,
    __global const unsigned int* iIndexer,
    __global const unsigned int* iConnections,
    __global const float* iWeights,
     const uint iAffectCount)
{
    const unsigned int aid = get_global_id(0);
    if ( aid >= iAffectCount ) return;

    const float3 initialNormal = vload3(aid, iInNormals);
    const unsigned int s = iIndexer[aid];
    const unsigned int e = iIndexer[aid+1];
    if (s == e) {
        vstore3(initialNormal, aid, iOutNormals);
        return;
    }

    float3 normal = initialNormal;
    for (unsigned int c = s; c < e; ++c) {
        float3 np = vload3(iConnections[c], iInNormals);
        normal = normal + ( iWeights[c] * np);
    }

    vstore3(normalize(normal), aid , iOutNormals);
}

//------------------------------------------------------------------------------
__kernel void calculateVertexFramesKernel(
    __global float* iResultFrames,
    __global const float* iSourceVerts,
    __global const unsigned int* iFrameIndexer,
    __global const unsigned int* iFramePairs,
    const uchar iInverse,
    const uint iAffectCount)
{
    const unsigned int aid = get_global_id(0);
    if ( aid >= iAffectCount ) return;

    const float16 frame = vfrm_matrix(aid, iSourceVerts, iFrameIndexer, iFramePairs);
    vstore16(iInverse ? mtx_inverse_fast(frame) : frame, aid, iResultFrames);
}

//------------------------------------------------------------------------------
__kernel void multMatricesKernel(
    __global float* iResultFrames,
    __global const float* iA,
    __global const float* iB,
    const uint iCount)
{
    const unsigned int aid = get_global_id(0);
    if ( aid >= iCount ) return;

    const float16 a = vload16(aid, iA);
    const float16 b = vload16(aid, iB);

    vstore16(mtx_mult(a, b), aid, iResultFrames);
}

//------------------------------------------------------------------------------
__kernel void postMultMatricesKernel(
    __global float* iResultFrames,
    __global const float* iFrames,
    const float16 iPostMtx,
    const uint iCount)
{
    const unsigned int aid = get_global_id(0);
    if ( aid >= iCount ) return;

    const float16 a = vload16(aid, iFrames);
    const float16 frame = mtx_mult(a, iPostMtx);

    vstore16(frame, aid, iResultFrames);
}

//------------------------------------------------------------------------------
__kernel void multMatrixPointsKernel(
    __global float* finalPos ,
    __global const float* initialPos,
    const float16 mtx ,
    const uint iCount)
{
    const unsigned int aid = get_global_id(0);
    if ( aid >= iCount ) return;

    float3 initialPosition = vload3( aid , initialPos );
    float3 finalPosition = mtx_pt_mult( mtx , initialPosition );
    vstore3( finalPosition , aid , finalPos );
}

//------------------------------------------------------------------------------
__kernel void calculateVertexFramesWithAffectMapKernel(
    __global float* iResultFrames,
    __global const float* iSourceVerts,
    __global const unsigned int* iAffectMap,
    __global const unsigned int* iFrameIndexer,
    __global const unsigned int* iFramePairs,
    const uchar iInverse,
    const uint iAffectCount)
{
    const unsigned int aid = get_global_id(0);
    if ( aid >= iAffectCount ) return;

    const float16 frame = vfrm_matrix_with_affectmap(aid, iSourceVerts, iAffectMap, iFrameIndexer, iFramePairs);
    vstore16(iInverse ? mtx_inverse_fast(frame) : frame , aid, iResultFrames);
}

//------------------------------------------------------------------------------
__kernel void calculateVertexNormalsAndTangentsWithAffectMapKernel(
    __global float* iNormals,
    __global float* iTangents,
    __global const float* iSourceVerts,
    __global const unsigned int* iAffectMap,
    __global const unsigned int* iFrameIndexer,
    __global const unsigned int* iFramePairs,
    __global const unsigned int* iTangentHints,
    const uint iAffectCount)
{
    const unsigned int aid = get_global_id(0);
    if ( aid >= iAffectCount ) return;

    const float3 normal = vfrm_normal_with_affectmap(aid, iSourceVerts, iAffectMap, iFrameIndexer, iFramePairs);
    const float3 tangent = vfrm_tangent_with_affectmap(aid, normal, iSourceVerts, iAffectMap, iFrameIndexer, iFramePairs, iTangentHints);

    vstore3(normal, aid, iNormals);
    vstore3(tangent, aid, iTangents);
}

//------------------------------------------------------------------------------
__kernel void calculateVertexFramesWithNormalKernel(
    __global float* iResultFrames,
    __global const float* iSourceVerts,
    __global const unsigned int* iFrameIndexer,
    __global const unsigned int* iFramePairs,
    __global const float* iNormals,
    const uchar iInverse,
    const uint iAffectCount)
{
    const unsigned int aid = get_global_id(0);
    if ( aid >= iAffectCount ) return;

    const float3 normal = vload3(aid, iNormals);
    const float16 frame = vfrm_matrix_with_normal(aid, normal, iSourceVerts, iFrameIndexer, iFramePairs);
    vstore16(iInverse ? mtx_inverse_fast(frame) : frame, aid, iResultFrames);
}

//------------------------------------------------------------------------------
__kernel void calculateSnapFramesKernel(
    __global float* iResultFrames,
    __global const float* iSourceVerts,
    __global const unsigned int* iUseMap,
    __global const unsigned int* iIndexer,
    __global const unsigned int* iVid,
    __global const float* iVidWeight,
    __global const float* iNormals,
    const uchar iInverse,
    const uint iAffectCount)
{
    const unsigned int uid = get_global_id(0);
    if ( uid >= iAffectCount ) return;

    const unsigned int s = iIndexer[uid];
    const unsigned int e = iIndexer[uid +1];

    if (s == e)
        return;

    float3 snap = (float3)(0.0f, 0.0f, 0.0f);
    float3 normal = (float3)(0.0f, 0.0f, 0.0f);
    for (unsigned int c = s+1; c < e; ++c) {
        const float3 p = vload3(iVid[c], iSourceVerts);
        const float3 n = vload3(iVid[c], iNormals);

        snap += iVidWeight[c] * p;
        normal += iVidWeight[c] * n;
    }

    const unsigned int tangent_index_offset = iVid[s];
    const float3 t1 = vload3(iVid[s+1], iSourceVerts);
    const float3 t2 = vload3(iVid[s+1+tangent_index_offset], iSourceVerts);
    const float3 tangent = 0.5f * (t1 + t2) - snap;

    const float16 frame = vfrm_create(normalize(normal), tangent, snap);
    vstore16(iInverse ? mtx_inverse_fast(frame) : frame, uid, iResultFrames);
}

//------------------------------------------------------------------------------
__kernel void inverseMatricesKernel(
    __global float* iResultFrames,
    __global const float* iFrames,
    const uint iCount)
{
    const unsigned int aid = get_global_id(0);
    if ( aid >= iCount ) return;

    const float16 a = vload16(aid, iFrames);

    vstore16(mtx_inverse_fast(a), aid, iResultFrames);
}

//------------------------------------------------------------------------------
__kernel void offsetDebugKernel(
    __global float* iOutPos ,
    __global const float* iInPos,
    __global const unsigned int* iAffectMap,
    const float iEnvelope,
    const float3 iOffset,
    const uint iAffectCount)
{
    unsigned int aid = get_global_id(0);
    if ( aid >= iAffectCount ) return;

    const unsigned int vid = (iAffectMap ? iAffectMap[aid] : aid);

    float3 pos = vload3(vid, iInPos) + iEnvelope * iOffset;
    vstore3(pos, vid, iOutPos);
}
