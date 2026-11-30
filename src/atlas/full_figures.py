"""Density images accumulate every frozen coordinate and preserve category colors in crowded bins."""
import numpy as np
from matplotlib import pyplot as plt
from matplotlib.colors import to_rgb
from matplotlib.lines import Line2D

from .batch_run import artifacts
from .figures import study_figures
from .full_export import arrays
from .publish import color_for


def density(xy,labels,*,permutation=None,resolution=740):
    """Each bin color is the mean of its paper colors, with opacity set by log(1+count)."""
    lo=np.min(xy,axis=0)
    hi=np.max(xy,axis=0)
    span=np.maximum(hi-lo,1e-9)
    resolution=min(resolution,max(32,int(np.ceil(2.5*np.sqrt(len(labels))))))
    scale=(resolution-1)/span.max()
    width,height=np.maximum(2,np.ceil(span*scale).astype(int)+1)
    count=np.zeros(width*height,dtype=np.int64)
    rgb=np.zeros((3,len(count)))
    palette=np.array([to_rgb(color_for(g)) for g in range(-1,int(labels.max())+1)])
    for pos in range(0,len(labels),65536):
        end=min(pos+65536,len(labels))
        coords=xy[pos:end] if permutation is None else xy[permutation[pos:end]]
        x,y=np.floor((coords-lo)*scale).astype(int).T
        flat=np.clip(x,0,width-1)+width*np.clip(y,0,height-1)
        shades=palette[labels[pos:end]+1]
        count+=np.bincount(flat,minlength=len(count))
        for channel in range(3):
            rgb[channel]+=np.bincount(flat,weights=shades[:,channel],minlength=len(count))
    avg=rgb.T/np.maximum(count[:,None],1)
    opacity=np.log1p(count)/max(np.log1p(count.max()),1e-12)
    image=1-(1-avg)*opacity[:,None]**.6
    return image.reshape(height,width,3),count.sum()


def full_figures(folder,output,config,evaluation):
    output.mkdir(parents=True,exist_ok=True)
    data=arrays(folder)
    pca=data["pca"][:,:2]
    labels=data["labels"]
    perm=np.random.default_rng(42).permutation(len(labels))
    alt=np.load(artifacts(folder)/"pca-labels.npy",mmap_mode="r")
    views=[(data["xy"],labels,None,"A   UMAP with primary topics"),(pca,labels,None,"B   PCA with primary topics"),
           (data["xy"],labels,perm,"C   Shuffled positions with primary topics"),(pca,alt,None,"D   PCA with ten-PC assignments")]
    figs,axes=plt.subplots(2,2,figsize=(10,6.3),layout="constrained")
    for ix,(ax,(coords,assign,order,title)) in enumerate(zip(axes.flat,views,strict=True)):
        image,total=density(coords,assign,permutation=order)
        if total!=config["count"]:raise ValueError("The density figure lost papers")
        ax.imshow(image,origin="lower",interpolation="nearest");ax.set_axis_off();ax.set_title(title,loc="left",fontsize=10)
        if ix==0:
            fig,one=plt.subplots(figsize=(10.5,5.5),layout="constrained")
            one.imshow(image,origin="lower",interpolation="nearest");one.set_axis_off()
            legend=sorted((t for t in config["topics"] if t[0]>=0),key=lambda t:-t[2])[:6]
            legend+=[t for t in config["topics"] if t[0]<0]
            handles=[Line2D([],[],marker="o",linestyle="",color=c,markersize=6,label=f"{name} ({n:,})") for _,name,n,c in legend]
            if handles:one.legend(handles=handles,loc="center left",bbox_to_anchor=(1,.5),frameon=False,fontsize=8,title="Largest topics")
            fig.savefig(output/"atlas.png",dpi=165,bbox_inches="tight",pad_inches=.1);plt.close(fig)
    figs.savefig(output/"comparisons.png",dpi=160,bbox_inches="tight",pad_inches=.13);plt.close(figs)
    study_figures(output,evaluation)
