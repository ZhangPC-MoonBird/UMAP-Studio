"""Spatial expression in the source image coordinate frame (x right, y down)."""
from collections import Counter
import numpy as np
import pandas as pd
import matplotlib as mpl
from matplotlib.collections import EllipseCollection
from matplotlib.transforms import Affine2D
from scipy.spatial import cKDTree

from plots import colors, gradient, norm, number, colorbar, GREY


def display_diameter(points):
    """Fallback display size only. Never infer a physical capture diameter."""
    if len(points) > 1:
        step = max(1, len(points)//10000)
        nearest = cKDTree(points).query(points[::step], k=2)[0][:,1]
        nearest = nearest[np.isfinite(nearest) & (nearest>0)]
        if len(nearest):
            return float(np.median(nearest))*.84
    return 1.


def prepare_spatial(p):
    if not p.ds.spatial:
        raise ValueError("没有可用的切片坐标。请检查 Seurat 的 images 或 H5AD 的 obsm/spatial。")
    requested = p.o.get("section",next(iter(p.ds.spatial)))
    if requested and requested not in p.ds.spatial:
        raise ValueError("未找到所选切片，请重新选择。")
    names = [requested] if requested else list(p.ds.spatial)
    p.showlegend = p.o.get("legend",True)
    p.split = ""
    p.hit_sections = []
    p.slices = {}
    p.spatial_meta = p.o.get("spatialMode") == "group"
    p.spatial_cat = p.spatial_meta and not p.o.get("continuous")
    p.spot_ids = p.spatial_meta is False and not p.genes
    p.info.update(spatial=True,images=0,slices=[],overview=p.spot_ids)
    chosen = np.zeros(len(p.mask),bool)
    for name in names:
        section=p.ds.spatial[name]
        valid=np.isfinite(section["xy"]).all(axis=1)
        subset=valid & p.mask
        if subset.any():
            if (chosen & subset).any():
                raise ValueError("同一条形码属于多张切片，请选择单张查看。")
            chosen |= subset
            p.slices[name] = dict(section,valid=valid,ids=np.flatnonzero(subset))
    if not p.slices:
        raise ValueError("此切片在当前筛选下没有可显示的点。请更换切片或移除筛选。")
    if len(p.slices)<len(names):
        p.info["notes"].append("已跳过筛选后没有有效坐标的切片")
    scale_mask=chosen
    if requested and len(p.ds.spatial)>1 and p.o.get("allSliceScale"):
        scale_mask=np.zeros_like(chosen)
        for candidate in p.ds.spatial.values():
            scale_mask |= p.mask & np.isfinite(candidate["xy"]).all(axis=1)
    p.mask=chosen
    p.info["n"]=int(chosen.sum())
    if p.spatial_cat:
        p.vals,p.groups=p.cats(p.group,120)
        _,levels=p.ds.categories(p.group,2000)
        pal=colors(levels,p.o)
        p.colors={g:pal[g] for g in p.groups}
        counts=Counter(p.vals[chosen])
        p.info["legend"]=[dict(value=k,color=c,count=counts[k]) for k,c in p.colors.items()]
        p.spatial_labels=[p.group]
    elif p.spot_ids:
        p.vals=np.full(len(p.mask),"Spot",dtype=object)
        p.spatial_labels=["Spot"]
    else:
        if p.spatial_meta:
            p.spatial_labels=[p.group]
            p.mat=pd.to_numeric(p.ds.meta[p.group],errors="coerce").to_numpy(dtype=float,na_value=np.nan)[:,None]
            if not np.isfinite(p.mat[chosen]).any():
                raise ValueError("所选字段没有可显示的数值，请改用分类着色。")
        else:
            p.spatial_labels=p.genes
            p.mat=p.ds.expression(p.source,p.genes)
        missing=int((chosen & ~np.isfinite(p.mat).all(axis=1)).sum())
        if missing:
            p.info["notes"].append(f"{missing:,} 个点存在缺失值，缺失以灰色表示")
        p.cmap=gradient(p.o)
        p.spatial_scales=([norm(p.mat[scale_mask],p.o,p.info["notes"])]*len(p.spatial_labels)
                          if p.o.get("shared") else
                          [norm(p.mat[scale_mask,j],p.o,p.info["notes"]) for j in range(len(p.spatial_labels))])
        for key,scale in zip(p.spatial_labels,p.spatial_scales):
            p.report_scale(key,scale)


def geometry(p,name,item):
    xy=item["xy"]
    pts=xy[item["valid"]]
    diameter=item["diameter"] or display_diameter(pts)
    item["drawSize"]=diameter*number(p.o,"spotScale",1,.1,5)
    angle=float((p.o.get("rotations") or {}).get(name,0))
    if not np.isfinite(angle):
        raise ValueError("旋转角度无效。")
    item["angle"]=angle
    image=None
    if item["hasImage"] and (not p.o.get("cropImage",True) or
             (p.o.get("showImage",True) and number(p.o,"imageAlpha",.72,0,1)>0)):
        try:
            image=p.ds.tissue_image(name)
        except Exception as exc:
            p.info["notes"].append(f"{name} 底图未加载，已保留原坐标。{exc}")
    low,high=pts.min(axis=0),pts.max(axis=0)
    if image is not None:
        h,w=image.shape[:2]
        inside=(pts[:,0]>=-.5)&(pts[:,0]<w-.5)&(pts[:,1]>=-.5)&(pts[:,1]<h-.5)
        if not inside.all():
            p.info["notes"].append(f"{name} 有 {int((~inside).sum())} 个点超出底图边界，请核对坐标和缩放")
        if not inside.any():
            image=None
    margin=max(2*diameter, np.max(high-low)*.055, item["drawSize"]*.7)
    low,high=low-margin,high+margin
    if image is not None and not p.o.get("cropImage",True):
        low=np.minimum(low,[-.5,-.5])
        high=np.maximum(high,[w-.5,h-.5])
    center=(low+high)/2
    # In image coordinates positive angles rotate clockwise. Apply the same
    # affine to both the pixel extent and the spot centres; never rotate labels.
    rot=Affine2D().rotate_deg_around(*center,angle)
    corners=rot.transform([[low[0],low[1]],[low[0],high[1]],[high[0],high[1]],[high[0],low[1]]])
    item["rotxy"]=rot.transform(xy[item["ids"]])
    item["box"]=corners.min(axis=0),corners.max(axis=0)
    item["transform"]=rot
    if image is not None and p.o.get("showImage",True) and number(p.o,"imageAlpha",.72,0,1)>0:
        x0,y0=np.maximum(0,np.floor(low).astype(int))
        x1,y1=np.minimum([w,h],np.ceil(high+1).astype(int))
        if x1>x0 and y1>y0:
            item["extent"]=(x0-.5,x1-.5,y1-.5,y0-.5)
            item["image"]=image[y0:y1,x0:x1]
            p.info["images"]+=1
    p.info["slices"].append(dict(name=name,n=len(item["ids"]),angle=angle,
                                  estimated=item["diameter"] is None,diameter=diameter))


def draw_spatial(p):
    plans=[(name,j) for name in p.slices for j in range(len(p.spatial_labels))]
    many=len(plans)>1
    width,height=(4.6,4.05) if many else (6.7,5.85)
    if len(plans) in (7,8) and not p.o.get("columns"):
        p.o={**p.o,"columns":4}
    axes=p.grid(len(plans),width,height)
    for name,item in p.slices.items():
        geometry(p,name,item)
    if p.o.get("showImage",True) and number(p.o,"imageAlpha",.72,0,1)>0 and 0<p.info["images"]<len(p.slices):
        p.info["notes"].append("无匹配底图的切片仅显示原始空间点")
    for ax,(name,j) in zip(axes,plans):
        item=p.slices[name]
        ids=item["ids"]
        coordinates=item["rotxy"]
        label=p.spatial_labels[j]
        if "image" in item:
            ax.imshow(item["image"],origin="upper",extent=item["extent"],interpolation="none",
                      transform=item["transform"]+ax.transData,alpha=number(p.o,"imageAlpha",.72,0,1),
                      zorder=-2)
        if p.spatial_cat:
            vals=p.vals
            col=[p.colors[g] for g in vals[ids]]
        elif p.spot_ids:
            vals=p.vals
            col=["#128981"]
        else:
            vals=p.mat[:,j]
            v=vals[ids]
            if p.o.get("hideZero"):
                keep=v!=0
                ids,coordinates,v=ids[keep],coordinates[keep],v[keep]
            order=np.argsort(np.where(np.isfinite(v),v,-np.inf),kind="stable")
            ids,coordinates,v=ids[order],coordinates[order],v[order]
            scale=p.spatial_scales[j]
            col=p.cmap(scale(v))
            col[~np.isfinite(v)]=mpl.colors.to_rgba(GREY)
            colorbar(p.fig,ax,p.cmap,scale,fraction=.04,pad=.025,aspect=18,shrink=.58)
        if len(ids):
            size=item["drawSize"]
            layer=EllipseCollection([size],[size],[0],units="xy",offsets=coordinates,offset_transform=ax.transData,
                              facecolors=col,edgecolors="none",linewidths=0,alpha=number(p.o,"alpha",.9,.05,1),zorder=2)
            layer.spot_diameter=size
            ax.add_collection(layer,autolim=False)
            if p.preview:
                p.hits.append((layer,ids,label,vals))
                p.hit_sections.append(name)
        elif p.o.get("hideZero"):
            p.info["notes"].append(f"{name} · {label} 隐藏零值后没有可见点")
        low,high=item["box"]
        ax.set_xlim(low[0],high[0])
        ax.set_ylim(high[1],low[1])
        ax.set_aspect("equal",adjustable="box")
        ax.set_axis_off()
        ax.set_title(name if p.spot_ids else f"{label}  ·  {name}",weight="bold",pad=6)
    if p.spatial_cat and p.showlegend and not p.preview:
        p.add_legend(axes,p.colors,p.group,marker=True)
    for item in p.slices.values():
        item.pop("image",None)


def spatial_table(p):
    """One record per selected spot, in source order, including hidden zeroes."""
    blocks=[]
    for name,item in p.slices.items():
        ids=item["ids"]
        original=item["xy"][ids]
        shown=item["rotxy"]
        rows=dict(section=name,barcode=p.ds.meta.index[ids],x=original[:,0],y=original[:,1],
                  display_x=shown[:,0],display_y=shown[:,1],clockwise_degrees=item["angle"])
        if p.spatial_meta:
            rows["field"]=p.group
            rows["value"]=p.vals[ids] if p.spatial_cat else p.mat[ids,0]
        elif not p.spot_ids:
            rows["source"]=p.source
            for j,key in enumerate(p.genes):
                rows["gene:"+key]=p.mat[ids,j]
        blocks.append(pd.DataFrame(rows))
    return pd.concat(blocks,ignore_index=True)
